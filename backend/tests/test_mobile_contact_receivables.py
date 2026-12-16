"""Y-02-T23 — the mobile contact card's balance owing and overdue
(``GET contacts/<id>/receivables``) equal the contact's row of the aged receivables summary
report, bucket by bucket and in total, on the K-03 historical fixture (as at 30 June: ON owes
983.50 of which 63.00 overdue; BC 224.00, all overdue) and at another date (31 July); a contact
with nothing open answers zeros; a bad date is a 400; another organisation's contact is a 404."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.reports.engine import registry
from tests.ar_aging_helpers import AS_AT, historical_books
from tests.contact_helpers import contact
from tests.sales_helpers import sales_books

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    found = historical_books()
    client = Client()
    client.force_login(found["owner"])
    found["client"] = client
    found["base"] = f"/api/v1/o/{found['org'].public_id}/contacts"
    return found


def _card(books: dict[str, Any], who: Any, as_of: str) -> dict[str, Any]:
    answer = books["client"].get(f"{books['base']}/{who.public_id}/receivables", {"as_of": as_of})
    assert answer.status_code == 200, answer.content
    body: dict[str, Any] = answer.json()
    return body


def _report_row(books: dict[str, Any], who: Any, as_of: str) -> list[Decimal]:
    result = registry.get("aged_receivables_summary").run(books["org"], {"as_of": as_of})
    row = next(r for r in result.rows if r.key == f"contact:{who.public_id}")
    return [v or D("0") for v in row.values]


@pytest.mark.parametrize("as_of", [AS_AT.isoformat(), "2026-07-31"])
def test_card_equals_the_ar_aging_row(books: dict[str, Any], as_of: str) -> None:
    for who in (books["customers"]["ON"], books["customers"]["BC"]):
        card = _card(books, who, as_of)
        row = _report_row(books, who, as_of)
        assert [D(b["amount"]) for b in card["buckets"]] == row[:-1]
        assert D(card["balance"]) == row[-1]
        assert D(card["current"]) == row[0]
        assert D(card["overdue"]) == sum(row[1:-1], D("0"))
        assert card["currency"] == "CAD" and card["as_of"] == as_of


def test_figures_as_at_30_june(books: dict[str, Any]) -> None:
    on = _card(books, books["customers"]["ON"], AS_AT.isoformat())
    assert (on["balance"], on["current"], on["overdue"]) == ("983.50", "920.50", "63.00")
    assert [b["key"] for b in on["buckets"]] == ["current", "1_30", "31_60", "61_90", "over_90"]
    assert on["open_documents"] == 4  # A, B, the prepayment and the credit note
    bc = _card(books, books["customers"]["BC"], AS_AT.isoformat())
    assert (bc["balance"], bc["current"], bc["overdue"]) == ("224.00", "0.00", "224.00")


def test_nothing_open_bad_date_and_other_organisation(books: dict[str, Any]) -> None:
    with_nothing = contact(books["org"], "Quiet Customer Ltd", roles=["customer"])
    card = _card(books, with_nothing, AS_AT.isoformat())
    assert (card["balance"], card["overdue"], card["open_documents"]) == ("0.00", "0.00", 0)
    url = f"{books['base']}/{books['customers']['ON'].public_id}/receivables"
    assert books["client"].get(url, {"as_of": "june"}).status_code == 400
    other = sales_books("Another Org Inc.")
    stranger = other["customers"]["ON"]
    assert (
        books["client"].get(f"{books['base']}/{stranger.public_id}/receivables").status_code == 404
    )
