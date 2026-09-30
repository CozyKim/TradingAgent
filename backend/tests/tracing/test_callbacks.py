import json
from pathlib import Path
from typing import Any, NotRequired, TypedDict

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph

from trading_agent.tracing.callbacks import TraceCallbackHandler
from trading_agent.tracing.redact import Redactor
from trading_agent.tracing.writer import TraceWriter


class State(TypedDict):
    ticker: str
    report: NotRequired[str]


@tool
def latest_price(ticker: str) -> str:
    """현재가를 돌려준다."""
    return f"{ticker}=71000"


@tool
def broken_feed(ticker: str) -> str:
    """항상 실패하는 시세 도구."""
    raise RuntimeError(f"feed down for {ticker}")


def run_graph(run_dir: Path, node: Any) -> TraceWriter:
    builder = StateGraph(State)
    builder.add_node("analyst", node)
    builder.add_edge(START, "analyst")
    builder.add_edge("analyst", END)
    writer = TraceWriter(run_dir, Redactor({}))
    builder.compile().invoke({"ticker": "005930"}, {"callbacks": [TraceCallbackHandler(writer)]})
    return writer


def events(run_dir: Path, kind: str) -> list[dict[str, Any]]:
    all_events = [json.loads(line) for line in (run_dir / "trace.jsonl").read_text().splitlines()]
    return [e for e in all_events if e["kind"] == kind]


def test_llm_call_is_attributed_to_its_node_with_tokens(tmp_path: Path) -> None:
    usage = {"input_tokens": 12, "output_tokens": 3, "total_tokens": 15}
    llm = GenericFakeChatModel(messages=iter([AIMessage(content="bullish", usage_metadata=usage)]))

    def analyst(state: State) -> dict[str, Any]:
        return {"report": str(llm.invoke([HumanMessage(content=f"analyze {state['ticker']}")]).content)}

    run_graph(tmp_path / "run", analyst)
    [event] = events(tmp_path / "run", "llm_call")
    assert (event["node"], event["step"], event["tokens"]) == ("analyst", 1, {"in": 12, "out": 3})
    payload = (tmp_path / "run" / event["payload"]).read_text()
    assert "analyze 005930" in payload
    assert "bullish" in payload


def test_tool_call_is_attributed_to_its_node(tmp_path: Path) -> None:
    def analyst(state: State) -> dict[str, Any]:
        return {"report": latest_price.invoke({"ticker": state["ticker"]})}

    run_graph(tmp_path / "run", analyst)
    [event] = events(tmp_path / "run", "tool_call")
    assert (event["node"], event["tool"]) == ("analyst", "latest_price")
    assert "005930=71000" in (tmp_path / "run" / event["payload"]).read_text()


def test_tool_error_is_recorded_before_the_node_fails(tmp_path: Path) -> None:
    def analyst(state: State) -> dict[str, Any]:
        return {"report": broken_feed.invoke({"ticker": state["ticker"]})}

    with pytest.raises(RuntimeError, match="feed down"):
        run_graph(tmp_path / "run", analyst)
    [event] = events(tmp_path / "run", "error")
    assert event["node"] == "analyst"
    assert "feed down" in event["message"]
