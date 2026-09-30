import json
from decimal import Decimal
from pathlib import Path
from typing import Any, NotRequired, TypedDict

import pytest
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from trading_agent.agent.order.broker import MODE_ENV
from trading_agent.agent.order.proposal import OrderProposal, Side
from trading_agent.cli import main


class State(TypedDict):
    ticker: str
    as_of: str
    proposal: NotRequired[OrderProposal]


def propose(state: State) -> dict[str, Any]:
    """포트폴리오 매니저 역할의 가짜 노드."""
    return {"proposal": OrderProposal(state["ticker"], Side.BUY, Decimal("10"), None, "fake")}


def approval(state: State) -> dict[str, Any]:
    """사람 승인 게이트 역할의 가짜 노드."""
    interrupt(state.get("proposal"))
    return {}


def boom(state: State) -> dict[str, Any]:
    raise RuntimeError("node exploded")


def fake_graph() -> StateGraph[Any, Any, Any, Any]:
    builder = StateGraph(State)
    builder.add_node("propose", propose)
    builder.add_node("approval", approval)
    builder.add_edge(START, "propose")
    builder.add_edge("propose", "approval")
    builder.add_edge("approval", END)
    return builder


def failing_graph() -> StateGraph[Any, Any, Any, Any]:
    builder = StateGraph(State)
    builder.add_node("boom", boom)
    builder.add_edge(START, "boom")
    builder.add_edge("boom", END)
    return builder


def run(tmp_path: Path, *extra: str, loader: Any = fake_graph) -> int:
    return main(
        ["run", "--ticker", "005930", "--as-of", "2026-09-30", "--out", str(tmp_path), *extra], load_graph=loader
    )


@pytest.fixture(autouse=True)
def dry_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(MODE_ENV, raising=False)


def test_run_writes_evidence_and_stops_at_interrupt(tmp_path: Path) -> None:
    assert run(tmp_path) == 0
    [run_dir] = list(tmp_path.iterdir())
    assert {p.name for p in run_dir.iterdir()} == {
        "summary.json",
        "trace.jsonl",
        "payloads",
        "final_state.json",
        "proposal.json",
    }
    summary = json.loads((run_dir / "summary.json").read_text())
    assert summary["interrupted"] is True
    assert summary["errors"] == []
    proposal = json.loads((run_dir / "proposal.json").read_text())
    assert proposal["ticker"] == "005930"
    assert proposal["quantity"] == "10"
    kinds = [json.loads(line)["kind"] for line in (run_dir / "trace.jsonl").read_text().splitlines()]
    assert kinds == ["node_end", "node_end", "interrupt"]


def test_node_failure_is_recorded_and_exits_1(tmp_path: Path) -> None:
    assert run(tmp_path, loader=failing_graph) == 1
    [run_dir] = list(tmp_path.iterdir())
    summary = json.loads((run_dir / "summary.json").read_text())
    assert [e["node"] for e in summary["errors"]] == ["boom"]
    assert "node exploded" in summary["errors"][0]["message"]


def test_ticker_cannot_escape_the_runs_directory(tmp_path: Path) -> None:
    assert (
        main(
            ["run", "--ticker", "../../evil/x", "--as-of", "2026-09-30", "--out", str(tmp_path)], load_graph=fake_graph
        )
        == 0
    )
    [run_dir] = list(tmp_path.iterdir())
    assert run_dir.parent == tmp_path
    assert "/" not in run_dir.name


def test_two_runs_in_the_same_second_get_distinct_directories(tmp_path: Path) -> None:
    assert run(tmp_path) == 0
    assert run(tmp_path) == 0
    assert len(list(tmp_path.iterdir())) == 2


@pytest.mark.parametrize("mode", ["live", "LIVE"])
def test_live_or_unknown_mode_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str) -> None:
    monkeypatch.setenv(MODE_ENV, mode)
    assert run(tmp_path) == 2
    assert list(tmp_path.iterdir()) == []


def test_invalid_as_of_is_refused(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert (
        main(["run", "--ticker", "005930", "--as-of", "2026/09/30", "--out", str(tmp_path)], load_graph=fake_graph) == 2
    )
    assert "YYYY-MM-DD" in capsys.readouterr().err


def test_missing_build_graph_is_reported(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["graph"]) == 2
    assert "그래프 미구현" in capsys.readouterr().err


def test_graph_prints_mermaid_and_docstrings(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["graph"], load_graph=fake_graph) == 0
    out = capsys.readouterr().out
    assert "propose --> approval" in out
    assert "포트폴리오 매니저 역할의 가짜 노드." in out


def test_compiled_graph_is_rejected(capsys: pytest.CaptureFixture[str]) -> None:
    def compiled() -> Any:
        return fake_graph().compile()

    assert main(["graph"], load_graph=compiled) == 2
    assert "컴파일하지 않은 StateGraph" in capsys.readouterr().err
