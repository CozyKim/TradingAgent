import asyncio
from decimal import Decimal

import pytest

from trading_agent.agent.order.approval import grant
from trading_agent.agent.order.broker import (
    MODE_ENV,
    DryRunBroker,
    LiveTradingUnavailable,
    current_mode,
    get_broker,
)
from trading_agent.agent.order.proposal import OrderProposal, Side


def test_default_mode_is_dry_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(MODE_ENV, raising=False)
    assert current_mode() == "dry-run"
    assert isinstance(get_broker(), DryRunBroker)


def test_live_mode_has_no_broker_yet(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(MODE_ENV, "live")
    with pytest.raises(LiveTradingUnavailable):
        get_broker()


@pytest.mark.parametrize("value", ["LIVE", " live", "dry_run", ""])
def test_unknown_mode_fails_closed(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv(MODE_ENV, value)
    with pytest.raises(ValueError, match=MODE_ENV):
        get_broker()


def test_dry_run_broker_records_and_returns_dry_receipt() -> None:
    broker = DryRunBroker()
    order = grant(OrderProposal("005930", Side.SELL, Decimal("2"), Decimal("70000"), "test"), "kjh")
    receipt = asyncio.run(broker.place(order))
    assert receipt.dry_run is True
    assert receipt.order_id.startswith("dry-")
    assert broker.placed == [order]
