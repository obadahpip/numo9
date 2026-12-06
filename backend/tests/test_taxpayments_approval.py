"""G-09-T13 — approval integration: an amount over the user's A-03 limit → awaiting_approval;
the approver is never the initiator. Acceptance: self-approval is impossible."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import override_settings

from numo9.accounts.models import User
from numo9.i18n.errors import CatalogueError
from numo9.rbac.duties import SelfApprovalRefused
from numo9.rbac.models import ApprovalLimit
from numo9.taxpayments.approvals import approve, request_payment
from numo9.taxpayments.history import timeline
from numo9.taxpayments.models import TaxPaymentError
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.taxpayment_helpers import obligation

pytestmark = pytest.mark.django_db


def member(org: Organisation, email: str, role: str, limit: str | None) -> User:
    user = User.objects.create_user(email, name=email.split("@")[0].title())
    OrganisationMember.objects.create(organisation=org, user=user, role=role)
    if limit is not None:
        with org_context(org):
            ApprovalLimit.objects.create(
                organisation=org, user=user, doc_type="tax_payment", max_amount=Decimal(limit)
            )
    return user


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    return {
        "org": org,
        "obl": obligation(org),  # 1,234.56
        "sara": member(org, "sara@maple.ca", "accountant_delegate", "1000.00"),
        "omar": member(org, "omar@maple.ca", "owner", "50000.00"),
        "noor": member(org, "noor@maple.ca", "admin", "500.00"),
        "pat": member(org, "pat@maple.ca", "employee", None),
    }


def test_within_limit_is_initiated(ctx: dict[str, Any]) -> None:
    started = request_payment(ctx["obl"], ctx["omar"])
    assert (started.created, started.payment.status) == (True, "initiated")


def test_over_limit_waits_and_another_person_approves(ctx: dict[str, Any]) -> None:
    pay = request_payment(ctx["obl"], ctx["sara"]).payment
    assert pay.status == "awaiting_approval"
    approved = approve(pay, ctx["omar"])
    assert (approved.status, approved.approved_by, approved.initiated_by) == (
        "initiated",
        ctx["omar"],
        ctx["sara"],
    )
    assert approved.approved_at is not None
    assert [(e.from_status, e.to_status, e.actor) for e in timeline(approved)] == [
        ("", "awaiting_approval", ctx["sara"]),
        ("awaiting_approval", "initiated", ctx["omar"]),
    ]


@override_settings(NUMO9_TAXPAY_STEP_UP_THRESHOLD="1000000.00")  # step-up has its own tests
def test_self_approval_is_impossible(ctx: dict[str, Any]) -> None:
    pay = request_payment(ctx["obl"], ctx["omar"], amount=Decimal("1234.56")).payment
    assert pay.status == "initiated"  # within Omar's limit: nothing to approve
    other = obligation(ctx["org"], natural_key="k2", amount_due=Decimal("60000.00"))
    big = request_payment(other, ctx["omar"]).payment  # over even the owner's limit
    assert big.status == "awaiting_approval"
    with pytest.raises(SelfApprovalRefused) as error:
        approve(big, ctx["omar"])
    assert (error.value.detail.code, error.value.status_code) == (  # type: ignore[union-attr]
        "approval.self_approval",
        403,
    )
    assert "someone else has to approve it" in str(error.value)


def test_approver_needs_permission_and_a_high_enough_limit(ctx: dict[str, Any]) -> None:
    pay = request_payment(ctx["obl"], ctx["sara"]).payment
    with pytest.raises(TaxPaymentError) as missing:
        approve(pay, ctx["pat"])
    assert missing.value.error_dict["user"][0].code == "taxpayments.approval.permission"
    with pytest.raises(CatalogueError) as limit:
        approve(pay, ctx["noor"])
    assert limit.value.detail.code == "approval.limit_exceeded"  # type: ignore[union-attr]
    assert approve(pay, ctx["omar"]).status == "initiated"


def test_initiating_needs_the_permission(ctx: dict[str, Any]) -> None:
    with pytest.raises(TaxPaymentError) as error:
        request_payment(ctx["obl"], ctx["pat"])
    assert error.value.error_dict["user"][0].code == "taxpayments.payment.permission"
