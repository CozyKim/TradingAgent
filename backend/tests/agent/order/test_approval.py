from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, cast

import pytest

from trading_agent.agent.order.approval import ApprovedOrder, grant
from trading_agent.agent.order.proposal import OrderProposal, Side

PROPOSAL = OrderProposal("005930", Side.BUY, Decimal("1"), None, "test")


def test_grant_creates_approved_order() -> None:
    approved = grant(PROPOSAL, approver="kjh")
    assert approved.proposal is PROPOSAL
    assert approved.approver == "kjh"
    assert approved.approved_at.tzinfo is UTC


def test_direct_construction_is_rejected() -> None:
    with pytest.raises(PermissionError, match="grant"):
        ApprovedOrder(PROPOSAL, "kjh", datetime.now(UTC), cast(Any, object()))


def test_blank_approver_is_rejected() -> None:
    with pytest.raises(ValueError, match="approver"):
        grant(PROPOSAL, approver=" ")
