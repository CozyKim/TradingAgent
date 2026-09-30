from decimal import Decimal
from typing import Any, cast

import pytest

from trading_agent.agent.order.proposal import OrderProposal, Side


def make(**overrides: Any) -> OrderProposal:
    fields: dict[str, Any] = {
        "ticker": "005930",
        "side": Side.BUY,
        "quantity": Decimal("10"),
        "limit_price": Decimal("71000"),
        "rationale": "test",
    }
    fields.update(overrides)
    return OrderProposal(**fields)


def test_market_order_has_no_limit_price() -> None:
    assert make(limit_price=None).limit_price is None


def test_fractional_quantity_is_allowed() -> None:
    assert make(quantity=Decimal("0.35")).quantity == Decimal("0.35")


@pytest.mark.parametrize("field", ["quantity", "limit_price"])
def test_float_is_rejected(field: str) -> None:
    with pytest.raises(TypeError, match="Decimal"):
        make(**{field: cast(Any, 10.5)})


@pytest.mark.parametrize("value", ["0", "-1", "NaN", "Infinity"])
def test_non_positive_or_non_finite_quantity_is_rejected(value: str) -> None:
    with pytest.raises(ValueError, match="quantity"):
        make(quantity=Decimal(value))


def test_blank_ticker_is_rejected() -> None:
    with pytest.raises(ValueError, match="ticker"):
        make(ticker="  ")


@pytest.mark.parametrize("raw", ["hold", "buy", "SELL"])
def test_raw_string_side_is_rejected(raw: str) -> None:
    with pytest.raises(TypeError, match="side"):
        make(side=cast(Any, raw))


def test_parsed_side_is_accepted() -> None:
    assert make(side=Side("sell")).side is Side.SELL
