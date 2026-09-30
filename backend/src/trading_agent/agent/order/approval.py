"""사람 승인 — ApprovedOrder 는 grant() 로만 만들어진다."""

from dataclasses import dataclass
from datetime import UTC, datetime

from trading_agent.agent.order.proposal import OrderProposal


class _ApprovalToken:
    __slots__ = ()


_TOKEN = _ApprovalToken()


@dataclass(frozen=True, slots=True)
class ApprovedOrder:
    proposal: OrderProposal
    approver: str
    approved_at: datetime
    _token: _ApprovalToken

    def __post_init__(self) -> None:
        if self._token is not _TOKEN:
            raise PermissionError("ApprovedOrder 는 grant() 로만 만든다")


def grant(proposal: OrderProposal, approver: str) -> ApprovedOrder:
    """사람이 승인한 제안을 실행 가능한 주문으로 바꾼다. 승인 게이트 노드만 부른다."""
    if not approver.strip():
        raise ValueError("approver 가 비어 있다")
    return ApprovedOrder(proposal, approver, datetime.now(UTC), _TOKEN)
