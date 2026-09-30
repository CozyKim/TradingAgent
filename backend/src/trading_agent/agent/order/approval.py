"""사람 승인 — ApprovedOrder 는 grant() 로만 만들어지고, 승인된 내용과 서명이 묶여 있다."""

import dataclasses
import hashlib
import hmac
import json
import secrets
from datetime import UTC, datetime
from typing import NewType

from trading_agent.agent.order.proposal import OrderProposal

_Signature = NewType("_Signature", str)
_KEY = secrets.token_bytes(32)


def _sign(proposal: OrderProposal, approver: str, approved_at: datetime) -> _Signature:
    """승인 내용 전체에 대한 HMAC. 제안의 필드는 dataclass 정의에서 읽으므로 새 필드도 자동으로 서명에 들어간다.

    키는 프로세스마다 새로 만들어져 다른 프로세스의 서명은 통하지 않는다.
    """
    fields = {
        field.name: None if value is None else str(value)
        for field in dataclasses.fields(proposal)
        for value in [getattr(proposal, field.name)]
    }
    message = json.dumps([fields, approver, approved_at.isoformat()], ensure_ascii=False, sort_keys=True).encode()
    return _Signature(hmac.new(_KEY, message, hashlib.sha256).hexdigest())


@dataclasses.dataclass(frozen=True, slots=True)
class ApprovedOrder:
    proposal: OrderProposal
    approver: str
    approved_at: datetime
    signature: _Signature = dataclasses.field(repr=False)

    def __post_init__(self) -> None:
        expected = _sign(self.proposal, self.approver, self.approved_at)
        if not hmac.compare_digest(str(self.signature).encode(), expected.encode()):
            raise PermissionError("ApprovedOrder 는 grant() 로만 만든다 — 서명이 승인 내용과 맞지 않는다")


def grant(proposal: OrderProposal, approver: str) -> ApprovedOrder:
    """사람이 승인한 제안을 실행 가능한 주문으로 바꾼다. 승인 게이트 노드만 부른다."""
    if not approver.strip():
        raise ValueError("approver 가 비어 있다")
    approved_at = datetime.now(UTC)
    return ApprovedOrder(proposal, approver, approved_at, _sign(proposal, approver, approved_at))
