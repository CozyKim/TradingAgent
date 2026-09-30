import copy
import dataclasses
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, cast

import pytest

from trading_agent.agent.order.approval import ApprovedOrder, grant
from trading_agent.agent.order.proposal import OrderProposal, Side

PROPOSAL = OrderProposal("005930", Side.BUY, Decimal("1"), None, "test")
OTHER = OrderProposal("000660", Side.BUY, Decimal("1000"), None, "not approved")


def test_grant_creates_approved_order() -> None:
    approved = grant(PROPOSAL, approver="kjh")
    assert approved.proposal is PROPOSAL
    assert approved.approver == "kjh"
    assert approved.approved_at.tzinfo is UTC


def test_direct_construction_is_rejected() -> None:
    with pytest.raises(PermissionError, match="grant"):
        ApprovedOrder(PROPOSAL, "kjh", datetime.now(UTC), cast(Any, "forged"))


@pytest.mark.parametrize(
    "changes",
    [
        {"proposal": OTHER},
        {"approver": "someone-else"},
        {"approved_at": datetime.now(UTC) - timedelta(days=1)},
    ],
)
def test_replacing_an_approved_field_is_rejected(changes: dict[str, Any]) -> None:
    approved = grant(PROPOSAL, approver="kjh")
    with pytest.raises(PermissionError, match="grant"):
        dataclasses.replace(approved, **changes)


def test_unchanged_copies_stay_valid() -> None:
    approved = grant(PROPOSAL, approver="kjh")
    assert dataclasses.replace(approved) == approved
    assert copy.deepcopy(approved) == approved


def test_signature_is_hidden_from_repr() -> None:
    assert "signature" not in repr(grant(PROPOSAL, approver="kjh"))


def test_blank_approver_is_rejected() -> None:
    with pytest.raises(ValueError, match="approver"):
        grant(PROPOSAL, approver=" ")
