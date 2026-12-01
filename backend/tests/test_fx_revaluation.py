"""R-02-T07 — unrealised exchange revaluation: preview, post, automatic reversal next period.

Acceptance: the reversal is posted on day 1 of the next period. Fixture (Bank of Canada USD
1.3684 on 15 Jun, 1.3500 on 30 Jun): an invoice of USD 1,130.00 (AR 1,546.29), a USD 500.00 bill
booked on AP (684.20) and USD 1,000.00 received in a USD account (1,368.40). At 30 Jun:

=============  ==========  ========  ========  ==========
row            foreign     carried   revalued  adjustment
=============  ==========  ========  ========  ==========
receivable     1,130.00    1,546.29  1,525.50  −20.79
payable        −500.00     −684.20   −675.00   +9.20
bank           1,000.00    1,368.40  1,350.00  −18.40
=============  ==========  ========  ========  ==========

Net unrealised loss 29.99: one Adjusting journal dated 30 Jun reversing itself on 1 Jul — the
C-03 job posts the reversal that day and AR is back at 1,546.29. The preview is what posts; a
second revaluation of the date is refused, so is a date with nothing to revalue; the API serves
preview, post (201 / 409), list and detail.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client

from numo9.banking.services import create_bank_account
from numo9.banking.transactions import MoneyLine, MoneySpec, record_bank_transaction
from numo9.currencies.revaluation import RevaluationRefused, post_revaluation, preview
from numo9.ledger.models import Account, JournalEntry
from numo9.ledger.reversals import post_due_reversals
from numo9.ledger.services import post_journal
from numo9.ledger.trial_balance import trial_balance
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from tests.contact_helpers import contact
from tests.fx_helpers import DAY, D, fx_books, ledger_lines, rate, role_balance
from tests.sales_helpers import draft

pytestmark = pytest.mark.django_db
JUN30, JUL1 = dt.date(2026, 6, 30), dt.date(2026, 7, 1)


@pytest.fixture
def books() -> dict[str, Any]:
    books = fx_books()
    org = books["org"]
    rate(DAY, "1.3684")
    rate(JUN30, "1.3500")
    approve(draft(books, [("1", "1000.00", "sales.ON.standard")], currency="USD"), books["owner"])
    books["usd"] = create_bank_account(org, type="chequing", display_name="USD", currency="USD")
    with org_context(org):
        sales = Account.objects.get(code="4000")
        expense = Account.objects.filter(subtype="operating_expense").order_by("code")[0]
        ap = Account.objects.get(system_role="ap")
        supplier = contact(org, "Acme Tiles Inc.", roles=["supplier"])
        books["supplier"] = supplier
        record_bank_transaction(
            MoneySpec(
                kind="receive",
                bank_account=books["usd"],
                date=DAY,
                tax_mode="no_tax",
                lines=[MoneyLine(account=sales, amount=D("1000.00"))],
            ),
            user=books["owner"],
        )
        post_journal(
            JournalSpec(
                date=DAY,
                type="purchase",
                lines=(
                    LineSpec(expense, debit=D("684.20"), currency="USD", foreign_amount=D("500")),
                    LineSpec(
                        ap,
                        credit=D("684.20"),
                        contact=supplier,
                        currency="USD",
                        foreign_amount=D("-500"),
                    ),
                ),
            ),
            organisation=org,
            user=books["owner"],
        )
    return books


def summary(rows: list[Any]) -> list[tuple[str, Any, Any, Any, Any]]:
    return [(r.kind, r.foreign, r.carried, r.revalued, r.adjustment) for r in rows]


def test_preview_restates_ar_ap_and_bank_at_the_period_end_rate(books: dict[str, Any]) -> None:
    rows = preview(books["org"], JUN30)
    assert summary(rows) == [
        ("receivable", D("1130.00"), D("1546.29"), D("1525.50"), D("-20.79")),
        ("payable", D("-500.00"), D("-684.20"), D("-675.00"), D("9.20")),
        ("bank", D("1000.00"), D("1368.40"), D("1350.00"), D("-18.40")),
    ]
    assert rows[0].contact == books["customer"] and rows[1].contact == books["supplier"]
    assert all(r.rate == D("1.35") for r in rows)


def test_post_then_the_reversal_is_posted_on_day_one(books: dict[str, Any]) -> None:
    org = books["org"]
    shown = [row.as_dict() for row in preview(org, JUN30)]
    revaluation = post_revaluation(org, JUN30, books["owner"])
    assert revaluation.rows == shown  # preview = posted
    assert (revaluation.total, revaluation.reverse_on) == (D("-29.99"), JUL1)
    entry = revaluation.journal_entry
    assert (entry.date, entry.type, entry.journal_type, entry.auto_reverse_on) == (
        JUN30,
        "adjustment",
        "adjusting",
        JUL1,
    )
    lines = ledger_lines(entry, org)
    assert [line[1:] for line in lines] == [
        (D("0"), D("20.79"), "USD", D("0.00")),
        (D("9.20"), D("0"), "USD", D("0.00")),
        (D("0"), D("18.40"), "USD", D("0.00")),
        (D("29.99"), D("0"), None, None),
    ]
    assert lines[3][0] == "4520"
    assert role_balance(org, "ar", books["customer"]) == (D("1525.50"), D("1130.00"))
    with org_context(org):
        assert trial_balance("accounting").balanced
    # the C-03 job, on 1 Jul (Toronto noon)
    assert post_due_reversals(dt.datetime(2026, 7, 1, 16, 0, tzinfo=dt.UTC)) >= 1
    with org_context(org):
        reversal = JournalEntry.objects.get(reversal_of=entry)
        entry.refresh_from_db()
    assert (reversal.date, entry.status) == (JUL1, "reversed")
    assert role_balance(org, "ar", books["customer"]) == (D("1546.29"), D("1130.00"))
    assert role_balance(org, "fx_gain_loss")[0] == D("0")
    # still the revaluation of 30 Jun: not posted twice
    with pytest.raises(RevaluationRefused) as refused:
        post_revaluation(org, JUN30, books["owner"])
    assert refused.value.code == "currencies.revaluation.exists"


def test_nothing_to_revalue_is_refused(books: dict[str, Any]) -> None:
    with pytest.raises(RevaluationRefused) as refused:
        post_revaluation(books["org"], dt.date(2026, 5, 31), books["owner"])
    assert refused.value.code == "currencies.revaluation.nothing"


def test_api_preview_post_list_detail(books: dict[str, Any]) -> None:
    client = Client()
    client.force_login(books["owner"])
    base = f"/api/v1/o/{books['org'].public_id}/fx-revaluations"
    shown = client.get(f"{base}/preview", {"date": "2026-06-30"})
    assert shown.status_code == 200, shown.content
    body = shown.json()
    assert (body["total"], body["reverse_on"], body["posted"]) == ("-29.99", "2026-07-01", None)
    assert [r["adjustment"] for r in body["rows"]] == ["-20.79", "9.20", "-18.40"]
    made = client.post(base, {"date": "2026-06-30"}, content_type="application/json")
    assert made.status_code == 201, made.content
    assert made.json()["rows"] == body["rows"]  # what the preview showed is what posted
    assert made.json()["status"] == "posted"
    again = client.post(base, {"date": "2026-06-30"}, content_type="application/json")
    assert (again.status_code, again.json()["code"]) == (409, "currencies.revaluation.exists")
    listed = client.get(base).json()["results"]
    assert [r["id"] for r in listed] == [made.json()["id"]]
    detail = client.get(f"{base}/{made.json()['id']}").json()
    assert detail["journal"]["url"].endswith(made.json()["journal"]["id"])
    assert client.get(f"{base}/preview", {"date": "2026-06-30"}).json()["posted"] == detail["id"]
