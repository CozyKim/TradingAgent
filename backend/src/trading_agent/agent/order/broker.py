"""주문 실행 경계 — 승인된 주문만 받고, live/dry-run 은 current_mode() 한 곳에서 정한다."""

import os
import uuid
from dataclasses import dataclass, field
from typing import Literal, Protocol

from trading_agent.agent.order.approval import ApprovedOrder

MODE_ENV = "TRADING_AGENT_MODE"

Mode = Literal["dry-run", "live"]


class LiveTradingUnavailable(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class OrderReceipt:
    order_id: str
    dry_run: bool


class Broker(Protocol):
    async def place(self, order: ApprovedOrder) -> OrderReceipt: ...


@dataclass
class DryRunBroker:
    """주문을 기록만 한다. 기본 broker 다."""

    placed: list[ApprovedOrder] = field(default_factory=list[ApprovedOrder])

    async def place(self, order: ApprovedOrder) -> OrderReceipt:
        self.placed.append(order)
        return OrderReceipt(order_id=f"dry-{uuid.uuid4().hex[:12]}", dry_run=True)


def current_mode() -> Mode:
    """TRADING_AGENT_MODE 를 읽는다. 없으면 dry-run, 알 수 없는 값이면 실패한다."""
    raw = os.environ.get(MODE_ENV, "dry-run")
    if raw == "dry-run":
        return "dry-run"
    if raw == "live":
        return "live"
    raise ValueError(f"{MODE_ENV} 는 'dry-run' 또는 'live' 여야 한다: {raw!r}")


def get_broker() -> Broker:
    if current_mode() == "live":
        raise LiveTradingUnavailable("TossBroker 가 아직 없다 — live 주문 경로가 존재하지 않는다")
    return DryRunBroker()
