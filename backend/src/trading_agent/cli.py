"""검증 CLI — 그래프를 dry-run 으로 실행해 증거(run 디렉터리)를 남기고, 그래프 구조를 출력한다."""

import argparse
import asyncio
import importlib
import inspect
import re
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import StateGraph
from langgraph.graph.state import CompiledStateGraph

from trading_agent.agent.order.broker import current_mode
from trading_agent.tracing.callbacks import TraceCallbackHandler
from trading_agent.tracing.writer import TraceWriter

GRAPH_MODULE = "trading_agent.agent.graph"
DEFAULT_RUNS_DIR = Path(__file__).resolve().parents[2] / "runs"
EXIT_OK = 0
EXIT_FAILED = 1
EXIT_REFUSED = 2
UNSAFE_PATH_CHARS = re.compile(r"[^A-Za-z0-9._-]")

Builder = StateGraph[Any, Any, Any, Any]
Compiled = CompiledStateGraph[Any, Any, Any, Any]
GraphLoader = Callable[[], Builder]


class GraphContractError(RuntimeError):
    """build_graph() 가 없거나, 컴파일하지 않은 StateGraph 를 돌려주지 않을 때."""


def load_graph_builder() -> Builder:
    """trading_agent.agent.graph.build_graph() 를 실행 시점에 찾는다."""
    module = importlib.import_module(GRAPH_MODULE)
    build: GraphLoader | None = getattr(module, "build_graph", None)
    if build is None:
        raise GraphContractError(f"그래프 미구현: {GRAPH_MODULE} 에 build_graph() 가 없다")
    return build()


def _builder(load_graph: GraphLoader) -> Builder:
    builder = load_graph()
    if isinstance(builder, CompiledStateGraph):
        raise GraphContractError(
            "build_graph() 는 컴파일하지 않은 StateGraph 를 돌려줘야 한다 — 컴파일은 실행하는 쪽이 한다"
        )
    return builder


@dataclass
class _RunState:
    started: dict[str, float] = field(default_factory=dict[str, float])
    names: dict[str, tuple[str, int]] = field(default_factory=dict[str, tuple[str, int]])
    interrupts: list[Any] = field(default_factory=list[Any])
    node_failed: bool = False


async def _stream(graph: Compiled, inputs: dict[str, Any], config: RunnableConfig, writer: TraceWriter) -> _RunState:
    state = _RunState()
    try:
        async for event in graph.astream(inputs, config, stream_mode="debug"):
            kind, step, payload = event["type"], event["step"], event["payload"]
            if kind == "task":
                state.started[payload["id"]] = time.perf_counter()
                state.names[payload["id"]] = (payload["name"], step)
            elif kind == "task_result":
                started = state.started.pop(payload["id"], None)
                ms = None if started is None else (time.perf_counter() - started) * 1000
                if payload.get("error") is not None:
                    state.node_failed = True
                    writer.event("error", node=payload["name"], step=step, ms=ms, message=repr(payload["error"]))
                    continue
                result: dict[str, Any] = payload["result"] or {}
                updated = sorted(result)
                writer.event("node_end", node=payload["name"], step=step, ms=ms, payload=result, updated=updated)
                for interrupt in payload["interrupts"]:
                    state.interrupts.append(interrupt["value"])
                    writer.event("interrupt", node=payload["name"], step=step, payload=interrupt["value"])
    except Exception as error:
        if state.node_failed:
            raise
        # 노드 하나만 돌다 실패하면 LangGraph 가 task_result 를 보내지 않는다 — 그때는 시작만 된 task 가 실패한 노드다.
        for task_id, started in state.started.items():
            name, step = state.names[task_id]
            ms = (time.perf_counter() - started) * 1000
            writer.event("error", node=name, step=step, ms=ms, message=repr(error))
        if not state.started:
            writer.event("error", node=None, step=None, message=repr(error))
        raise
    return state


def _new_run_dir(out: Path, ticker: str) -> Path:
    """<UTC 타임스탬프>-<ticker>. ticker 의 경로 문자는 _ 로 바꾸고, 같은 초에 겹치면 -2, -3 을 붙인다."""
    base = f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{UNSAFE_PATH_CHARS.sub('_', ticker)}"
    candidate, suffix = out / base, 2
    while candidate.exists():
        candidate, suffix = out / f"{base}-{suffix}", suffix + 1
    return candidate


def _run(args: argparse.Namespace, load_graph: GraphLoader) -> int:
    graph = _builder(load_graph).compile(checkpointer=InMemorySaver())
    run_dir = _new_run_dir(Path(args.out), args.ticker)
    run_id = run_dir.name
    writer = TraceWriter(run_dir)
    config: RunnableConfig = {
        "configurable": {"thread_id": run_id},
        "callbacks": [TraceCallbackHandler(writer)],
    }
    inputs = {"ticker": args.ticker, "as_of": args.as_of}
    failed = False
    interrupts: list[Any] = []
    try:
        interrupts = asyncio.run(_stream(graph, inputs, config, writer)).interrupts
    except Exception:
        failed = True
    writer.write_json("final_state.json", graph.get_state(config).values)
    if interrupts:
        writer.write_json("proposal.json", interrupts[0])
    summary = writer.close(interrupted=bool(interrupts))
    sys.stdout.write(f"{writer.run_dir}\n")
    sys.stdout.write(
        f"events={summary['events']} interrupted={summary['interrupted']} errors={len(summary['errors'])}\n"
    )
    return EXIT_FAILED if failed else EXIT_OK


def _node_doc(runnable: object) -> str:
    for attr in ("func", "afunc"):
        fn = getattr(runnable, attr, None)
        doc = getattr(fn, "__doc__", None) if callable(fn) else None
        if isinstance(doc, str) and doc.strip():
            return inspect.cleandoc(doc)
    return ""


def _graph(load_graph: GraphLoader) -> int:
    drawable = _builder(load_graph).compile().get_graph()
    sys.stdout.write(drawable.draw_mermaid() + "\n")
    for node_id, node in drawable.nodes.items():
        if node_id.startswith("__"):
            continue
        sys.stdout.write(f"## {node_id}\n{_node_doc(node.data) or '(docstring 없음)'}\n\n")
    return EXIT_OK


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="trading-agent", description="에이전트 그래프 검증 CLI (항상 dry-run)")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="그래프를 실행하고 승인 interrupt 에서 멈춘다")
    run.add_argument("--ticker", required=True)
    run.add_argument("--as-of", required=True, help="YYYY-MM-DD")
    run.add_argument("--out", default=str(DEFAULT_RUNS_DIR))
    commands.add_parser("graph", help="그래프 구조(mermaid)와 노드 docstring 을 출력한다")
    return parser


def _require_date(value: str) -> None:
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise ValueError(f"--as-of 는 YYYY-MM-DD 형식이어야 한다: {value!r}") from None


def main(argv: Sequence[str] | None = None, *, load_graph: GraphLoader = load_graph_builder) -> int:
    args = _parser().parse_args(argv)
    try:
        if current_mode() == "live":
            sys.stderr.write("live 모드에서는 검증 CLI 를 실행하지 않는다 (TRADING_AGENT_MODE=live)\n")
            return EXIT_REFUSED
        if args.command == "run":
            _require_date(args.as_of)
            return _run(args, load_graph)
        return _graph(load_graph)
    except (GraphContractError, ValueError) as error:
        sys.stderr.write(f"{error}\n")
        return EXIT_REFUSED
