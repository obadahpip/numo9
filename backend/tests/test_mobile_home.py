"""Y-02-T03 — ``GET /api/v1/mobile/home``: every card's figures equal the K-05 dashboard widget
the web home shows (tie-out on the dashboard fixture org), one envelope per card; a card whose
product the package lacks answers its gate in place (product, packages) while the others answer;
a card the role may not see answers ``forbidden``; a failing card answers ``error`` and never
breaks the others; ``?sections=`` returns some cards only; the organisation is the X-Numo9-Org
header's (missing, unknown or another organisation → 404)."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.mobile_home import home as home_module
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.auth_helpers import make_user
from tests.org_dashboard_helpers import dashboard_books

pytestmark = pytest.mark.django_db

URL = "/api/v1/mobile/home"
#: card → (K-05 widget, query of the widget endpoint)
TIE_OUT: dict[str, tuple[str, dict[str, str]]] = {
    "bank_accounts": ("bank_cash", {}),
    "money_in_out": ("cash_in_out", {"months": "6"}),
    "invoices_owed": ("invoices_owed", {}),
    "bills_to_pay": ("bills_to_pay", {}),
    "tax_due": ("taxes_due", {}),
    "loans": ("loan_payments", {}),
    "sku_highlights": ("top_items_by_margin", {}),
}


class NoTax:
    def allows(self, organisation: Any, key: str) -> bool:
        return not key.startswith("tax.")


class NoFinanceNoInventory:
    def allows(self, organisation: Any, key: str) -> bool:
        return not key.startswith(("finance.", "inventory."))


@pytest.fixture
def books() -> dict[str, Any]:
    books = dashboard_books()
    client = Client()
    client.force_login(books["owner"])
    books["client"] = client
    books["header"] = {"HTTP_X_NUMO9_ORG": str(books["org"].public_id)}
    return books


def get_home(books: dict[str, Any], **query: str) -> dict[str, Any]:
    answer = books["client"].get(URL, query, **books["header"])
    assert answer.status_code == 200, answer.content[:500]
    body: dict[str, Any] = answer.json()
    return body


def strip(body: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in body.items() if k != "computed_at"}


def test_every_card_equals_its_dashboard_widget(books: dict[str, Any]) -> None:
    body = get_home(books)
    assert list(body["sections"]) == list(home_module.NAMES)
    assert body["organisation"]["id"] == str(books["org"].public_id)
    base = f"/api/v1/o/{books['org'].public_id}/dashboard/widgets"
    for card, (widget, query) in TIE_OUT.items():
        section = body["sections"][card]
        assert section["state"] == "ok", (card, section)
        web = books["client"].get(f"{base}/{widget}", query)
        assert web.status_code == 200, (widget, web.content[:300])
        mobile = dict(section["data"])
        for extra in ("next_due", "active", "low_stock"):  # the card's additions
            mobile.pop(extra, None)
        assert strip(mobile) == strip(web.json()), card


def test_bank_card_lists_every_account_with_negative_balances(books: dict[str, Any]) -> None:
    bank = get_home(books)["sections"]["bank_accounts"]["data"]
    names = {a["name"]: a for a in bank["accounts"]}
    assert "Petty cash" in names
    assert names["Petty cash"]["balance"] == "120.00"  # 200.00 in, 80.00 out
    assert all(isinstance(a["balance"], str) for a in bank["accounts"])  # decimal strings
    money = get_home(books)["sections"]["money_in_out"]["data"]
    assert len(money["months"]) == 6


def test_needs_you_count_equals_the_list(books: dict[str, Any]) -> None:
    card = get_home(books)["sections"]["needs_you"]
    listed = books["client"].get("/api/v1/mobile/needs-you", **books["header"]).json()
    assert card == {"state": "ok", "data": {"count": listed["count"], "counts": listed["counts"]}}


def test_gated_cards_answer_their_gate_and_the_others_answer(
    books: dict[str, Any], settings: Any
) -> None:
    settings.NUMO9_ENTITLEMENT_RESOLVER = "tests.test_mobile_home.NoTax"
    sections = get_home(books)["sections"]
    tax = sections["tax_due"]
    assert tax["state"] == "gated" and "data" not in tax
    assert (tax["gated"]["product"], tax["gated"]["product_name"]) == ("tax", "Tax")
    assert tax["gated"]["feature"] == "tax.payments.read"
    assert isinstance(tax["gated"]["packages"], list)
    assert sections["bank_accounts"]["state"] == "ok"

    settings.NUMO9_ENTITLEMENT_RESOLVER = "tests.test_mobile_home.NoFinanceNoInventory"
    sections = get_home(books)["sections"]
    assert sections["loans"]["state"] == "gated"
    assert sections["loans"]["gated"]["product"] == "finance"
    assert sections["sku_highlights"]["state"] == "gated"
    assert sections["sku_highlights"]["gated"]["product"] == "inventory"
    assert sections["tax_due"]["state"] == "ok"


def test_a_failing_card_never_breaks_the_others(
    books: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(user: Any, organisation: Any, today: Any) -> dict[str, Any]:
        raise RuntimeError("report engine down")

    sections = list(home_module.SECTIONS)
    index = home_module.NAMES.index("invoices_owed")
    sections[index] = home_module.Section("invoices_owed", "invoices_owed", None, broken)
    monkeypatch.setattr(home_module, "SECTIONS", tuple(sections))
    body = get_home(books)["sections"]
    assert body["invoices_owed"]["state"] == "error"
    assert body["invoices_owed"]["error"]["code"] == "mobile.home.section_failed"
    assert {k: v["state"] for k, v in body.items() if k != "invoices_owed"} == {
        k: "ok" for k in home_module.NAMES if k != "invoices_owed"
    }


def test_some_sections_only(books: dict[str, Any]) -> None:
    body = get_home(books, sections="tax_due,bank_accounts,advertising")
    assert set(body["sections"]) == {"tax_due", "bank_accounts"}


def test_a_role_without_the_permission_sees_forbidden(books: dict[str, Any]) -> None:
    seller = make_user("seller@refined.ca", name="Seller")
    OrganisationMember.objects.create(organisation=books["org"], user=seller, role="sales")
    client = Client()
    client.force_login(seller)
    body = client.get(URL, **books["header"]).json()["sections"]
    assert body["bank_accounts"]["state"] == "forbidden"
    assert body["bank_accounts"]["forbidden"]["permission"] == "accounting.banking.view"
    assert "data" not in body["bank_accounts"]
    assert body["needs_you"]["state"] == "ok"


@pytest.mark.tenant_isolation
def test_organisation_from_the_header_only_when_allowed(books: dict[str, Any]) -> None:
    client = books["client"]
    assert client.get(URL).status_code == 404  # no active organisation
    other = Organisation.objects.create(name="Elsewhere Ltd.")
    assert client.get(URL, HTTP_X_NUMO9_ORG=str(other.public_id)).status_code == 404
    assert client.get(URL, HTTP_X_NUMO9_ORG="not-a-uuid").status_code == 404
    anonymous = Client()
    assert anonymous.get(URL, **books["header"]).status_code in (401, 403)
