"""O-05-T07 — tax payments in the portal: the G-09 portal summary (taxes due + payments awaiting
approval) with the approve / pay entry points for authorised people. Acceptance: "Unauthorised
role sees view-only" — a role that may see tax payments but not approve them gets every waiting
payment with ``can_approve`` false (the screen shows the view-only sentence), a role without tax
payments gets 403; approving goes through the G-09 flow (limits, never the initiator)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.accounts.models import User
from numo9.rbac.models import ApprovalLimit
from numo9.taxpayments.models import PaymentStatus
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.portal_helpers import browser
from tests.taxpayment_flow_helpers import ready
from tests.taxpayment_helpers import payment

pytestmark = pytest.mark.django_db


def _world() -> dict[str, Any]:
    ctx = ready()
    org, owner, obl = ctx["org"], ctx["owner"], ctx["obl"]
    dana = User.objects.create_user("dana@maple.ca", name="Dana Delegate")
    OrganisationMember.objects.create(organisation=org, user=dana, role="accountant_delegate")
    clerk = User.objects.create_user("cal@maple.ca", name="Cal Clerk")
    OrganisationMember.objects.create(organisation=org, user=clerk, role="sales")
    waiting = payment(obl, status=PaymentStatus.AWAITING_APPROVAL, initiated_by=dana)
    return {**ctx, "dana": dana, "clerk": clerk, "waiting": waiting, "owner": owner}


def test_authorised_owner_can_approve_and_the_flow_is_g09s() -> None:
    w = _world()
    org = w["org"]
    url = f"/api/v1/o/{org.public_id}/portal/taxes"
    body = browser(w["owner"]).get(url).json()
    assert body["may_approve"] is True and body["may_pay"] is True
    [item] = body["awaiting_approval"]
    assert item["id"] == str(w["waiting"].public_id)
    assert item["can_approve"] is True and item["amount"] == "1234.56"
    assert body["count"] == 0  # the obligation has a payment in flight: nothing more to pay
    # The entry point: the G-09 approve endpoint, with its own checks.
    approve = browser(w["owner"]).post(
        f"/api/v1/o/{org.public_id}/tax-payments/payments/{item['id']}/approve",
        content_type="application/json",
    )
    assert approve.status_code == 200, approve.content
    assert browser(w["owner"]).get(url).json()["awaiting_approval"] == []


def test_a_role_without_approval_sees_view_only() -> None:
    w = _world()
    url = f"/api/v1/o/{w['org'].public_id}/portal/taxes"
    body = browser(w["dana"]).get(url).json()
    assert body["may_approve"] is False and body["may_pay"] is True
    assert [i["can_approve"] for i in body["awaiting_approval"]] == [False]
    assert browser(w["clerk"]).get(url).status_code == 403  # no tax payments at all


def test_the_limit_still_applies_through_the_g09_flow() -> None:
    w = _world()
    org, owner = w["org"], w["owner"]
    with org_context(org):
        ApprovalLimit.objects.filter(user=owner).update(max_amount=Decimal("1000"))
    item = (
        browser(owner).get(f"/api/v1/o/{org.public_id}/portal/taxes").json()["awaiting_approval"][0]
    )
    refused = browser(owner).post(
        f"/api/v1/o/{org.public_id}/tax-payments/payments/{item['id']}/approve",
        content_type="application/json",
    )
    assert refused.status_code == 403
    assert refused.json()["code"] == "approval.limit_exceeded"
