import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import cast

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


class Opaque:
    def __init__(self, secret: str) -> None:
        self.secret = secret

    def __repr__(self) -> str:
        return f"Opaque({self.secret!r})"


def strings_in(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        mapping = cast("dict[str, object]", value)
        return [text for key, item in mapping.items() for text in [key, *strings_in(item)]]
    if isinstance(value, list):
        return [text for item in cast("list[object]", value) for text in strings_in(item)]
    return []


def decoded_strings(run_dir: Path) -> list[str]:
    """디스크의 모든 JSON 문서를 풀어 문자열 값과 키를 모은다 — 이스케이프가 몇 겹이든 원래 문자열로 비교하기 위해."""
    found: list[str] = []
    for path in run_dir.rglob("*"):
        if path.suffix == ".jsonl":
            for line in path.read_text().splitlines():
                found += strings_in(json.loads(line))
        elif path.suffix == ".json":
            found += strings_in(json.loads(path.read_text()))
    return found


def test_secret_inside_repr_or_embedded_json_is_masked(tmp_path: Path) -> None:
    quoted, korean = 'pa"ss\\word-9', "비밀값-1234"
    writer = TraceWriter(tmp_path / "run", Redactor({"DB_PASSWORD": quoted, "APP_SECRET": korean}))
    writer.event(
        "error",
        node="market",
        step=1,
        payload={"exc": Opaque(quoted), "arguments": json.dumps({"pw": korean}), "raw": json.dumps({"pw": quoted})},
        message=repr(Opaque(quoted)),
    )
    summary = writer.close(interrupted=False)
    leak_forms = {quoted, korean, json.dumps(quoted)[1:-1], json.dumps(korean)[1:-1], repr(quoted)[1:-1]}
    for text in decoded_strings(tmp_path / "run") + strings_in(summary):
        for form in leak_forms:
            assert form not in text, (form, text)


def test_short_numeric_secret_does_not_corrupt_json(tmp_path: Path) -> None:
    writer = TraceWriter(tmp_path / "run", Redactor({"ACCOUNT_PASSWORD": "3120"}))
    writer.event("llm_call", node="market", step=1, ms=1.0, tokens={"in": 3120, "out": 1}, payload={"note": "pin 3120"})
    writer.close(interrupted=False)
    for line in (tmp_path / "run" / "trace.jsonl").read_text().splitlines():
        json.loads(line)
    assert json.loads((tmp_path / "run" / "summary.json").read_text())["nodes"]["market"]["tokens_in"] == 3120
    assert "3120" not in (tmp_path / "run" / "payloads/0001.json").read_text()


def test_pre_existing_empty_run_directory_is_refused(tmp_path: Path) -> None:
    (tmp_path / "run").mkdir()
    with pytest.raises(FileExistsError):
        TraceWriter(tmp_path / "run", Redactor({}))


def test_fields_cannot_override_reserved_keys(tmp_path: Path) -> None:
    writer = TraceWriter(tmp_path / "run", Redactor({}))
    seq = writer.event("error", node="market", step=1, message="x", seq=99, ts="1970-01-01")
    [line] = lines(tmp_path / "run")
    assert line["seq"] == seq == 1
    assert line["ts"] != "1970-01-01"


def test_close_returns_masked_copy(tmp_path: Path) -> None:
    writer = TraceWriter(tmp_path / "run", Redactor({"TOSS_APP_SECRET": SECRET}))
    writer.event("error", node="market", step=1, message=f"boom {SECRET}")
    summary = writer.close(interrupted=False)
    assert SECRET not in json.dumps(summary)
    writer.event("error", node="news", step=2, message="later")
    assert len(summary["errors"]) == 1
