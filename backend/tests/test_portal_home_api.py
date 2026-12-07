"""O-05-T04 — ``GET o/<org>/portal/home``: the feed, the KPI tiles (equal to the K-05 widgets'
figures), the mini-calendar and the counts. Acceptance: "Org 2 data never returned" — a second
organisation with its own pending items never shows up, its owner gets 404 on Org 1's portal;
tenant sweep of every portal route."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from freezegun import freeze_time

from numo9.ledger.models import Account
from numo9.purchases import bill_posting
from numo9.rbac.models import ApprovalLimit
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.bill_helpers import bill
from tests.contact_helpers import contact
from tests.portal_feed_helpers import TODAY, feed_world
from tests.portal_helpers import browser, person
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db


@pytest.fixture
def w(s3: str, monkeypatch: pytest.MonkeyPatch) -> EngagementWorld:
    from numo9.practice import catalogue

    monkeypatch.setattr(catalogue, "today", lambda: TODAY)
    return EngagementWorld()


def _org2_with_a_bill_due(w: EngagementWorld) -> tuple[Any, Any]:
    """Érable Bakery (Org 2) with its own owner and an overdue bill of 777.00."""
    from numo9.ledger.template import load_template

    org2 = w.erable
    load_template(org2, "ON")
    boss = person("eve@erable.ca", "Eve Érable")
    OrganisationMember.objects.create(organisation=org2, user=boss, role="owner")
    with org_context(org2):
        ApprovalLimit.objects.create(
            organisation=org2, user=boss, doc_type="bill", max_amount=Decimal("100000")
        )
        expense = Account.objects.filter(type="expense").order_by("code").first()
        supplier = contact(org2, "Flour Mill Inc.", roles=["supplier"])
    books = {"org": org2, "supplier": supplier, "expense": expense}
    posted = bill(
        books,
        [("1", "777")],
        date=TODAY - dt.timedelta(days=40),
        due_date=TODAY - dt.timedelta(days=5),
        supplier_invoice_no="F-1",
    )
    bill_posting.approve(posted, boss)
    return org2, boss


@freeze_time("2026-12-06 15:00:00")
def test_home_has_the_feed_tiles_calendar_and_counts(w: EngagementWorld) -> None:
    ctx = feed_world(w)
    org = ctx["org"]
    answer = browser(w.ana).get(f"/api/v1/o/{org.public_id}/portal/home")
    assert answer.status_code == 200, answer.content
    body = answer.json()
    assert body["as_of"] == "2026-12-06"
    assert [i["source"] for i in body["feed"]["items"]][:2] == ["signatures", "tax_payments"]
    tiles = {t["key"]: t for t in body["kpis"]}
    assert list(tiles) == ["cash", "owed_to_you", "to_pay", "next_deadline"]
    assert tiles["to_pay"]["state"] == "available"
    # The tiles are the K-05 widgets' own figures.
    widget = browser(w.ana).get(f"/api/v1/o/{org.public_id}/dashboard/widgets/bills_to_pay").json()
    assert tiles["to_pay"]["amount"] == widget["total"] == "1649.00"  # 400 + 250 + 999 open
    assert tiles["to_pay"]["overdue"] == widget["overdue"]
    cash = browser(w.ana).get(f"/api/v1/o/{org.public_id}/dashboard/widgets/bank_cash").json()
    assert tiles["cash"]["amount"] == cash["total"]
    assert tiles["owed_to_you"]["amount"] == "0.00"
    assert body["calendar"]["month"] == "2026-12"
    assert body["counts"] == {"approvals": 2, "messages": 0}  # the tax payment and the bill


@freeze_time("2026-12-06 15:00:00")
def test_a_role_without_the_figures_gets_forbidden_tiles(w: EngagementWorld) -> None:
    ctx = feed_world(w)
    body = browser(w.clerk).get(f"/api/v1/o/{ctx['org'].public_id}/portal/home").json()
    tiles = {t["key"]: t for t in body["kpis"]}
    assert tiles["cash"] == {"key": "cash", "state": "forbidden"}
    assert body["calendar"] is None and body["counts"] == {"approvals": 0, "messages": 0}


@freeze_time("2026-12-06 15:00:00")
def test_org_2_data_is_never_returned(w: EngagementWorld) -> None:
    ctx = feed_world(w)
    org, (org2, boss) = ctx["org"], _org2_with_a_bill_due(w)
    mine = browser(w.ana).get(f"/api/v1/o/{org.public_id}/portal/home").json()
    due = [i for i in mine["feed"]["items"] if i["source"] == "bills_due"]
    assert due[0]["amount"] == "650.00"  # Maple's two bills, never Érable's 777.00
    assert "777" not in str(mine)
    theirs = browser(boss).get(f"/api/v1/o/{org2.public_id}/portal/home").json()
    assert [(i["source"], i["amount"]) for i in theirs["feed"]["items"]] == [
        ("bills_due", "777.00")
    ]
    assert browser(boss).get(f"/api/v1/o/{org.public_id}/portal/home").status_code == 404
    assert browser(w.ana).get(f"/api/v1/o/{org2.public_id}/portal/home").status_code == 404


def test_tenant_sweep_of_the_portal_routes() -> None:
    results = run_sweep(urlconf="tests.portal_sweep_urls")
    assert [r.problems for r in results if not r.ok] == []
    assert sum(1 for r in results if r.kind == "scoped") >= 2
