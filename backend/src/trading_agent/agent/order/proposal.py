"""주문 제안 — decision 노드가 만들고 사람 승인 게이트로 넘긴다."""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum


class Side(StrEnum):
    BUY = "buy"
    SELL = "sell"


@dataclass(frozen=True, slots=True)
class OrderProposal:
    """주문 수치는 전부 Decimal 이다. limit_price 가 None 이면 시장가 주문이다."""

    ticker: str
    side: Side
    quantity: Decimal
    limit_price: Decimal | None
    rationale: str

    def __post_init__(self) -> None:
        if not self.ticker.strip():
            raise ValueError("ticker 가 비어 있다")
        _require_side(self.side)
        _require_positive_decimal("quantity", self.quantity)
        if self.limit_price is not None:
            _require_positive_decimal("limit_price", self.limit_price)


def _require_side(value: object) -> None:
    """LLM 출력의 "hold" 같은 값이 매수·매도로 해석되지 않게 Side 가 아니면 거부한다.

    문자열은 Side(값) 으로 바꿔 넘긴다.
    """
    if not isinstance(value, Side):
        raise TypeError(f"side 는 Side 여야 한다 (받은 값: {value!r})")


def _require_positive_decimal(name: str, value: object) -> None:
    if not isinstance(value, Decimal):
        raise TypeError(f"{name} 은 Decimal 이어야 한다 (받은 타입: {type(value).__name__})")
    if not value.is_finite() or value <= 0:
        raise ValueError(f"{name} 은 0보다 큰 유한한 값이어야 한다: {value}")
