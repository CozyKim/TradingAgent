"""LangChain 콜백으로 LLM·도구 호출을 잡아 TraceWriter 에 남긴다. 노드 귀속은 LangGraph metadata 로 한다."""

import time
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import BaseMessage
from langchain_core.outputs import ChatGeneration, LLMResult

from trading_agent.tracing.writer import TraceWriter


@dataclass(frozen=True, slots=True)
class _Pending:
    started: float
    node: str | None
    step: int | None
    name: str
    inputs: object


def _where(metadata: dict[str, Any] | None) -> tuple[str | None, int | None]:
    meta = metadata or {}
    node = meta.get("langgraph_node")
    step = meta.get("langgraph_step")
    return (node if isinstance(node, str) else None, step if isinstance(step, int) else None)


def _model_name(serialized: dict[str, Any], kwargs: dict[str, Any]) -> str:
    params: dict[str, Any] = kwargs.get("invocation_params") or {}
    for key in ("model", "model_name"):
        if isinstance(params.get(key), str):
            return params[key]
    name = kwargs.get("name") or serialized.get("name")
    return name if isinstance(name, str) else "unknown"


class TraceCallbackHandler(BaseCallbackHandler):
    def __init__(self, writer: TraceWriter) -> None:
        self._writer = writer
        self._pending: dict[UUID, _Pending] = {}

    def _start(self, run_id: UUID, metadata: dict[str, Any] | None, name: str, inputs: object) -> None:
        node, step = _where(metadata)
        self._pending[run_id] = _Pending(time.perf_counter(), node, step, name, inputs)

    def _finish(self, run_id: UUID) -> tuple[_Pending | None, float | None]:
        pending = self._pending.pop(run_id, None)
        if pending is None:
            return None, None
        return pending, (time.perf_counter() - pending.started) * 1000

    def on_chat_model_start(
        self,
        serialized: dict[str, Any],
        messages: list[list[BaseMessage]],
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        self._start(run_id, metadata, _model_name(serialized, kwargs), messages)

    def on_llm_start(
        self,
        serialized: dict[str, Any],
        prompts: list[str],
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        self._start(run_id, metadata, _model_name(serialized, kwargs), prompts)

    def on_llm_end(
        self,
        response: LLMResult,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        tags: list[str] | None = None,
        **kwargs: Any,
    ) -> None:
        pending, ms = self._finish(run_id)
        if pending is None:
            return
        tokens: dict[str, int | None] = {"in": None, "out": None}
        outputs: list[object] = []
        for generations in response.generations:
            for generation in generations:
                if isinstance(generation, ChatGeneration):
                    outputs.append(generation.message)
                    usage: dict[str, Any] = getattr(generation.message, "usage_metadata", None) or {}
                    tokens = {"in": usage.get("input_tokens"), "out": usage.get("output_tokens")}
                else:
                    outputs.append(generation.text)
        self._writer.event(
            "llm_call",
            node=pending.node,
            step=pending.step,
            ms=ms,
            payload={"model": pending.name, "input": pending.inputs, "output": outputs},
            model=pending.name,
            tokens=tokens,
        )

    def on_llm_error(
        self,
        error: BaseException,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        tags: list[str] | None = None,
        **kwargs: Any,
    ) -> None:
        pending, ms = self._finish(run_id)
        node, step = (pending.node, pending.step) if pending else (None, None)
        self._writer.event("error", node=node, step=step, ms=ms, message=f"llm: {error!r}")

    def on_tool_start(
        self,
        serialized: dict[str, Any],
        input_str: str,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        inputs: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        name = serialized.get("name")
        self._start(run_id, metadata, name if isinstance(name, str) else "tool", inputs or input_str)

    def on_tool_end(
        self,
        output: Any,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        **kwargs: Any,
    ) -> None:
        pending, ms = self._finish(run_id)
        if pending is None:
            return
        self._writer.event(
            "tool_call",
            node=pending.node,
            step=pending.step,
            ms=ms,
            payload={"tool": pending.name, "input": pending.inputs, "output": output},
            tool=pending.name,
        )

    def on_tool_error(
        self,
        error: BaseException,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        **kwargs: Any,
    ) -> None:
        pending, ms = self._finish(run_id)
        node, step = (pending.node, pending.step) if pending else (None, None)
        self._writer.event("error", node=node, step=step, ms=ms, message=f"tool: {error!r}")
