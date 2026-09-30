"""run 디렉터리에 trace 를 쓴다: summary.json, trace.jsonl, payloads/, 그리고 임의의 JSON 산출물."""

import dataclasses
import json
import threading
from datetime import UTC, datetime
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Any, Literal, cast

from trading_agent.tracing.redact import Redactor

EventKind = Literal["node_end", "llm_call", "tool_call", "interrupt", "error"]


def to_jsonable(value: object) -> Any:
    """json.dumps 의 default. 도메인 타입을 모르는 채로 흔한 타입을 문자열·dict 로 바꾼다."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: getattr(value, f.name) for f in dataclasses.fields(value)}
    model_dump = getattr(value, "model_dump", None)
    if callable(model_dump):
        return model_dump()
    return repr(value)


def _empty_node_summary() -> dict[str, float | int]:
    return {"ms": 0.0, "llm_calls": 0, "tokens_in": 0, "tokens_out": 0, "tool_calls": 0, "errors": 0}


class TraceWriter:
    def __init__(self, run_dir: Path, redactor: Redactor | None = None) -> None:
        self.run_dir = run_dir
        self._redact = redactor or Redactor()
        self._lock = threading.Lock()
        self._seq = 0
        self._started = datetime.now(UTC)
        self._nodes: dict[str, dict[str, float | int]] = {}
        self._errors: list[dict[str, Any]] = []
        run_dir.mkdir(parents=True, exist_ok=False)
        (run_dir / "payloads").mkdir()

    def _scrub(self, value: object) -> Any:
        """JSON 으로 쓸 수 있는 값으로 바꾸면서 모든 문자열(키 포함)에서 비밀값을 가린다. 마스킹은 여기 한 곳이다."""
        if isinstance(value, str):
            return self._redact(value)
        if value is None or isinstance(value, bool | int | float):
            return value
        if isinstance(value, dict):
            mapping = cast("dict[object, object]", value)
            return {self._redact(str(key)): self._scrub(item) for key, item in mapping.items()}
        if isinstance(value, list | tuple):
            sequence = cast("list[object] | tuple[object, ...]", value)
            return [self._scrub(item) for item in sequence]
        return self._scrub(to_jsonable(value))

    def _dumps(self, value: object, *, indent: int | None = None) -> str:
        return json.dumps(self._scrub(value), ensure_ascii=False, indent=indent)

    def write_json(self, name: str, value: object) -> Path:
        path = self.run_dir / name
        path.write_text(self._dumps(value, indent=2) + "\n", encoding="utf-8")
        return path

    def event(
        self,
        kind: EventKind,
        *,
        node: str | None,
        step: int | None,
        ms: float | None = None,
        payload: object = None,
        **fields: Any,
    ) -> int:
        with self._lock:
            self._seq += 1
            seq = self._seq
            line: dict[str, Any] = {
                **fields,
                "seq": seq,
                "ts": datetime.now(UTC).isoformat(),
                "step": step,
                "node": node,
                "kind": kind,
                "ms": None if ms is None else round(ms, 1),
            }
            if payload is not None:
                name = f"payloads/{seq:04d}.json"
                (self.run_dir / name).write_text(self._dumps(payload, indent=2) + "\n", encoding="utf-8")
                line["payload"] = name
            with (self.run_dir / "trace.jsonl").open("a", encoding="utf-8") as fh:
                fh.write(self._dumps(line) + "\n")
            self._aggregate(kind, node, ms, line)
            return seq

    def _aggregate(self, kind: EventKind, node: str | None, ms: float | None, line: dict[str, Any]) -> None:
        stats = self._nodes.setdefault(node or "(graph)", _empty_node_summary())
        if kind == "node_end" and ms is not None:
            stats["ms"] += ms
        elif kind == "llm_call":
            stats["llm_calls"] += 1
            tokens: dict[str, Any] = line.get("tokens") or {}
            stats["tokens_in"] += int(tokens.get("in") or 0)
            stats["tokens_out"] += int(tokens.get("out") or 0)
        elif kind == "tool_call":
            stats["tool_calls"] += 1
        elif kind == "error":
            stats["errors"] += 1
            self._errors.append({"seq": line["seq"], "node": node, "message": line.get("message")})

    def close(self, *, interrupted: bool) -> dict[str, Any]:
        with self._lock:
            summary: dict[str, Any] = {
                "started_at": self._started.isoformat(),
                "total_ms": round((datetime.now(UTC) - self._started).total_seconds() * 1000, 1),
                "events": self._seq,
                "interrupted": interrupted,
                "errors": self._errors,
                "nodes": {name: {k: round(v, 1) for k, v in s.items()} for name, s in self._nodes.items()},
            }
        self.write_json("summary.json", summary)
        masked: dict[str, Any] = self._scrub(summary)
        return masked
