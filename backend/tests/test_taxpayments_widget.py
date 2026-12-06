"""G-09-T32 — dashboard widget "Taxes due" (K-05) and the portal's tax payments data (O-05-T07
seam). Acceptance: the widget's total equals the Owing tab's total."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from freezegun import freeze_time

from numo9.accounts.models import User
from numo9.dashboard.data import widget_data
from numo9.dashboard.widgets import LIBRARY
from numo9.rbac.models import ApprovalLimit
from numo9.taxpayments.approvals import request_payment
from numo9.taxpayments.widget import portal_summary
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.taxpayment_flow_helpers import ready
from tests.taxpayment_helpers import obligation

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def frozen() -> Any:
    with freeze_time("2026-11-03 15:00:00", tick=True):
        yield


def test_widget_total_equals_the_owing_tab() -> None:
    ctx = ready()
    org, owner = ctx["org"], ctx["owner"]
    obligation(
        org,
        label="QST — October",
        kind="qst",
        agency="rq",
        program_account="1234567890TQ0001",
        due_date=dt.date(2026, 11, 30),
        amount_due=Decimal("410.10"),
        natural_key="qst:test",
    )
    obligation(
        org,
        label="GST/HST — Q2",
        amount_due=Decimal("-310.00"),
        natural_key="gst_hst:refund",
        due_date=dt.date(2026, 7, 31),
    )
    in_flight = obligation(
        org,
        label="Corporate instalment",
        kind="corp_instalment",
        program_account="123456782RC0001",
        amount_due=Decimal("2500.00"),
        due_date=dt.date(2026, 12, 15),
        natural_key="corp_instalment:t",
    )
    request_payment(in_flight, owner)  # in progress: not in the Owing tab
    client = Client()
    client.force_login(owner)
    tab = client.get(
        f"/api/v1/o/{org.public_id}/tax-payments/obligations/", {"tab": "owing"}
    ).json()
    body = widget_data("taxes_due", org, owner)
    assert body["amount"] == tab["owing_total"] == "1644.66"  # 1,234.56 + 410.10
    assert body["count"] == 2
    assert body["overdue"] == {"count": 1, "amount": "1234.56"}  # GST due 31 Oct
    assert [i["label"] for i in body["items"]] == [
        "GST/HST — 2026-07-01 to 2026-09-30",
        "QST — October",
    ]
    assert body["items"][0]["href"].endswith(f"?obligation={ctx['obl'].public_id}")
    assert body["refunds_expected"] == {"count": 1, "amount": "310.00"}
    widget = LIBRARY["taxes_due"]
    assert widget.feature == "tax.payments.read"


def test_portal_summary_lists_payments_awaiting_approval_with_who_may_approve() -> None:
    ctx = ready()
    org, owner = ctx["org"], ctx["owner"]
    sara = User.objects.create_user("sara@maple.ca", name="Sara Lavoie")
    OrganisationMember.objects.create(organisation=org, user=sara, role="accountant_delegate")
    with org_context(org):
        ApprovalLimit.objects.create(
            organisation=org, user=sara, doc_type="tax_payment", max_amount=Decimal("100")
        )
    waiting = request_payment(ctx["obl"], sara).payment
    as_owner = portal_summary(org, owner, dt.date(2026, 11, 3))
    as_sara = portal_summary(org, sara, dt.date(2026, 11, 3))
    [item] = as_owner["awaiting_approval"]
    assert item["id"] == str(waiting.public_id) and item["can_approve"] is True
    assert item["initiated_by"] == "Sara Lavoie" and item["amount"] == "1234.56"
    assert as_sara["awaiting_approval"][0]["can_approve"] is False  # never one's own (view-only)
    assert as_owner["count"] == 0  # in flight: not owing in the tab
