"""K-05-T11 — the organisation home's gaps (docs/xero_teardown.md §1 and §9.7; the screen side is
frontend/e2e/gap-04-60.spec.ts):

- gap-04: no advertising or app-store widget exists — the library is the nine widgets of the
  wireframes, none of them selling anything — and Bank & cash balances opens the owner's and the
  accountant's default home, answering for a new person at once;
- gap-60: the closing bank balance follows the organisation's **cash definition** (K-02-T09) and
  counts petty cash by default — the widget's total equals the cash flow statement's closing cash
  under both the default and a narrower definition; an organisation with no data answers every
  widget with zeros (``0.00`` / ``0``), never an empty or missing figure.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.dashboard.api import widget_body
from numo9.dashboard.data import widget_data
from numo9.dashboard.widgets import LIBRARY, ROLE_DEFAULTS
from numo9.orgsettings.service import get_settings
from numo9.reports.engine import registry
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.auth_helpers import make_user
from tests.org_dashboard_helpers import TODAY, dashboard_books

pytestmark = pytest.mark.django_db
D = Decimal
ADS = re.compile(r"\b(ad|ads|advert\w*|sponsor\w*|marketplace|app store|upgrade|offer)\b", re.I)


def closing_cash(org: Any) -> Decimal:
    result = registry.get("cash_flow").run(
        org, {"date_from": "2026-01-01", "date_to": TODAY.isoformat()}
    )
    value = next(r for r in result.totals if r.key == "cash_closing").values[0]
    return value or D("0.00")


@pytest.mark.gap("gap-04")
def test_no_advertising_and_bank_cash_on_the_default() -> None:
    assert set(LIBRARY) == {
        "bank_cash",
        "cash_in_out",
        "invoices_owed",
        "bills_to_pay",
        "deadlines",
        "pnl_snapshot",
        "account_watchlist",
        "exceptions",
        "approvals",
        "loan_payments",  # FN-03-T17, registered by the Finance module
        "top_items_by_margin",  # H-09-T11, registered by the Inventory module
        "management_kpis",  # H-13-T10, registered by the management KPIs
        "finance_kpis",  # FN-05-T13, registered by the Finance module
        "taxes_due",  # G-09-T32, registered by tax payments
        "deadline_calendar",  # O-04-T16, registered by the deadline calendar
        "disputes",  # P-05-T09, registered by refunds & disputes
    }
    for widget in LIBRARY.values():
        assert not ADS.search(f"{widget.key} {widget.name} {widget.description}"), widget.key
    for role in ("owner", "accountant"):
        assert ROLE_DEFAULTS[role][0] == "bank_cash", role
    org = Organisation.objects.create(name="New Ltd.")
    owner = make_user("owner@new.ca", name="Owner")
    OrganisationMember.objects.create(organisation=org, user=owner, role="owner")
    client = Client()
    client.force_login(owner)
    layout = client.get(f"/api/v1/o/{org.public_id}/dashboard").json()
    assert layout["widgets"][0]["key"] == "bank_cash"
    bank = client.get(f"/api/v1/o/{org.public_id}/dashboard/widgets/bank_cash")
    assert bank.status_code == 200 and bank.json()["total"] == "0.00"


@pytest.mark.gap("gap-60")
def test_bank_total_follows_the_cash_definition() -> None:
    books = dashboard_books()
    org = books["org"]
    default = widget_data("bank_cash", org, books["owner"], today=TODAY)
    petty = next(a for a in default["accounts"] if a["type"] == "cash")
    assert petty["in_cash"] and D(petty["balance"]) == D("120.00")
    with org_context(org):
        assert D(default["total"]) == closing_cash(org) == D("9420.00")
        settings = get_settings(org)
        settings.cash_definition = ["chequing"]
        settings.save()
    narrow = widget_data("bank_cash", org, books["owner"], today=TODAY)
    with org_context(org):
        assert D(narrow["total"]) == closing_cash(org) == D("9300.00")  # petty cash left out
    assert narrow["cash_definition"] == ["chequing"]
    assert not next(a for a in narrow["accounts"] if a["type"] == "cash")["in_cash"]
    assert len(narrow["accounts"]) == len(default["accounts"])  # still listed, not counted


@pytest.mark.gap("gap-60")
def test_no_data_renders_zeros() -> None:
    org = Organisation.objects.create(name="Empty Ltd.")
    owner = make_user("owner@empty.ca", name="Owner")
    OrganisationMember.objects.create(organisation=org, user=owner, role="owner")
    for key in LIBRARY:
        settings = LIBRARY[key].default_settings()
        if key == "account_watchlist":
            settings = {"accounts": []}
        body = widget_body(key, owner, org, settings)
        assert body["widget"] == key and body["as_of"]
    assert widget_body("bank_cash", owner, org, {})["total"] == "0.00"
    cash = widget_body("cash_in_out", owner, org, {"months": 6})
    assert len(cash["months"]) == 6
    assert all(m["in"] == m["out"] == "0.00" for m in cash["months"])
    for key in ("invoices_owed", "bills_to_pay"):
        aged = widget_body(key, owner, org, {})
        assert (aged["total"], aged["overdue"], aged["open_count"]) == ("0.00", "0.00", 0)
        assert all(b["amount"] == "0.00" for b in aged["buckets"])
    pnl = widget_body("pnl_snapshot", owner, org, {"period": "ytd"})
    assert (pnl["income"], pnl["expenses"], pnl["net"]) == ("0.00", "0.00", "0.00")
    exceptions = widget_body("exceptions", owner, org, {})
    assert exceptions["total"] == 0 and all(s["count"] == 0 for s in exceptions["severities"])
    assert widget_body("approvals", owner, org, {})["waiting"] == 0
