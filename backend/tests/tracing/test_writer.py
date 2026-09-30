import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage

from trading_agent.tracing.redact import Redactor
from trading_agent.tracing.writer import TraceWriter, to_jsonable

SECRET = "toss-secret-9f8e7d"


def lines(run_dir: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in (run_dir / "trace.jsonl").read_text().splitlines()]


def test_event_writes_index_line_and_payload(tmp_path: Path) -> None:
    writer = TraceWriter(tmp_path / "run", Redactor({}))
    seq = writer.event("node_end", node="market", step=1, ms=12.34, payload={"report": "up"}, updated=["report"])
    [line] = lines(tmp_path / "run")
    assert seq == 1
    assert line["kind"] == "node_end"
    assert line["node"] == "market"
    assert line["ms"] == 12.3
    assert line["updated"] == ["report"]
    assert json.loads((tmp_path / "run" / "payloads/0001.json").read_text()) == {"report": "up"}


def test_summary_aggregates_per_node(tmp_path: Path) -> None:
    writer = TraceWriter(tmp_path / "run", Redactor({}))
    writer.event("llm_call", node="bear_researcher", step=3, ms=4210.0, tokens={"in": 3120, "out": 640})
    writer.event("tool_call", node="bear_researcher", step=3, ms=15.0, tool="quotes")
    writer.event("node_end", node="bear_researcher", step=3, ms=4390.0, updated=["debate"])
    writer.event("error", node="news", step=2, message="timeout")
    summary = writer.close(interrupted=True)
    assert summary["nodes"]["bear_researcher"] == {
        "ms": 4390.0,
        "llm_calls": 1,
        "tokens_in": 3120,
        "tokens_out": 640,
        "tool_calls": 1,
        "errors": 0,
    }
    assert summary["errors"] == [{"seq": 4, "node": "news", "message": "timeout"}]
    assert summary["interrupted"] is True
    assert json.loads((tmp_path / "run" / "summary.json").read_text()) == summary


def test_llm_call_without_token_usage_counts_zero(tmp_path: Path) -> None:
    writer = TraceWriter(tmp_path / "run", Redactor({}))
    writer.event("llm_call", node="market", step=1, ms=1.0, tokens={"in": None, "out": None})
    assert writer.close(interrupted=False)["nodes"]["market"]["tokens_in"] == 0


def test_secret_never_reaches_disk(tmp_path: Path) -> None:
    writer = TraceWriter(tmp_path / "run", Redactor({"TOSS_APP_SECRET": SECRET}))
    writer.event("llm_call", node="market", step=1, payload={"prompt": f"key={SECRET}"}, model=SECRET)
    writer.write_json("final_state.json", {"note": SECRET})
    writer.close(interrupted=False)
    for path in (tmp_path / "run").rglob("*"):
        if path.is_file():
            assert SECRET not in path.read_text(), path


def test_existing_run_directory_is_refused(tmp_path: Path) -> None:
    TraceWriter(tmp_path / "run", Redactor({}))
    with pytest.raises(FileExistsError):
        TraceWriter(tmp_path / "run", Redactor({}))


def test_to_jsonable_handles_domain_types() -> None:
    @dataclass
    class Order:
        quantity: Decimal

    loaded = json.loads(json.dumps({"o": Order(Decimal("0.5")), "m": AIMessage(content="hi")}, default=to_jsonable))
    assert loaded["o"] == {"quantity": "0.5"}
    assert loaded["m"]["content"] == "hi"
