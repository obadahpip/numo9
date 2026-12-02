"""K-04-T08 — the budget feeds the E-01 commitment report.

Acceptance: the commitment report shows the remaining budget — per account, budget (the year's
amount in the approved budget), spent (posted actual of the year to date) and remaining = budget
− spent − open commitments, on screen (API) and in the export. Also: the Revised budget wins over
the Original, drafts and tax-book budgets aren't used, an account the budget doesn't plan shows a
zero budget (over budget), balance-sheet accounts and the supplier / month groupings have none.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.ledger.models import Account
from numo9.purchases.approvals import approve
from numo9.purchases.commitments import BUDGET_FEEDS, commitments
from numo9.tenancy.context import org_context
from tests.budget_helpers import budget, line
from tests.purchase_helpers import po, purchase_books

pytestmark = pytest.mark.django_db
D = Decimal
JUNE = dt.date(2026, 6, 30)


@pytest.fixture
def books() -> dict[str, Any]:
    from numo9.ledger.services import post_journal
    from numo9.ledger.validation import JournalSpec, LineSpec

    books = purchase_books()
    org = books["org"]
    with org_context(org):
        books["second"] = (
            Account.objects.filter(type="expense").exclude(pk=books["expense"].pk).order_by("code")
        ).first()
        books["bank"] = Account.objects.filter(subtype="bank").order_by("code").first()
        post_journal(
            JournalSpec(
                date=dt.date(2026, 3, 10),
                lines=(
                    LineSpec(books["expense"], debit=D("2000")),
                    LineSpec(books["bank"], credit=D("2000")),
                ),
            )
        )
    approve(po(books, [("10", "25.00")], date=dt.date(2026, 6, 15)), books["owner"])  # 250
    approve(
        po(books, [("4", "100.00")], account=books["second"], date=dt.date(2026, 6, 16)),
        books["owner"],
    )  # 400
    plan = budget(org, "FY2026 operating")
    for month in range(1, 13):
        line(plan, books["expense"], month, "1000")
    with org_context(org):
        plan.status = "approved"
        plan.save()
    books["plan"] = plan
    return books


def _rows(result: Any) -> dict[str, Any]:
    return {row.label.split(" · ")[0]: row for row in result.rows}


def test_commitment_shows_remaining_budget(books: dict[str, Any]) -> None:
    from numo9.budgets.feed import remaining_budget

    assert remaining_budget in BUDGET_FEEDS
    result = commitments(books["org"], by="account", date_to=JUNE)
    rows = _rows(result)
    planned = rows[books["expense"].code]
    assert (planned.amount, planned.budget, planned.spent) == (D("250.00"), D("12000"), D("2000"))
    assert planned.remaining == D("9750.00")  # 12,000 − 2,000 − 250
    assert planned.remaining == planned.budget - planned.spent - planned.amount
    unplanned = rows[books["second"].code]
    assert (unplanned.budget, unplanned.spent, unplanned.remaining) == (D("0"), D("0"), D("-400"))
    assert result.budget is not None and result.budget["name"] == "FY2026 operating"
    as_dict = result.as_dict()
    first = next(r for r in as_dict["rows"] if r["label"].startswith(books["expense"].code))
    assert (first["budget"], first["spent"], first["remaining"]) == (
        "12000.00",
        "2000.00",
        "9750.00",
    )


def test_spent_is_year_to_date(books: dict[str, Any]) -> None:
    from numo9.budgets.feed import remaining_budget

    pk = books["expense"].pk
    before = remaining_budget(books["org"], [pk], dt.date(2026, 2, 28))
    after = remaining_budget(books["org"], [pk], dt.date(2026, 3, 31))
    assert before.accounts[pk] == (D("12000"), D("0"))
    assert after.accounts[pk] == (D("12000"), D("2000"))
    bank = books["bank"].pk  # a balance-sheet account has no budget figures
    assert bank not in remaining_budget(books["org"], [bank], dt.date(2026, 3, 31)).accounts


def test_revised_wins_and_drafts_or_tax_budgets_are_not_used(books: dict[str, Any]) -> None:
    org = books["org"]
    revised = budget(org, "FY2026 revised", version="revised")
    line(revised, books["expense"], 1, "5000")
    draft_only = commitments(org, by="account", date_to=JUNE)
    assert draft_only.budget is not None
    assert draft_only.budget["name"] == "FY2026 operating"  # the revised one is still a draft
    tax = budget(org, "Tax plan", book="tax")
    line(tax, books["expense"], 1, "1")
    with org_context(org):
        tax.status = "approved"
        tax.save()
        revised.status = "approved"
        revised.save()
    result = commitments(org, by="account", date_to=JUNE)
    assert result.budget is not None
    assert result.budget["name"] == "FY2026 revised"
    assert _rows(result)[books["expense"].code].budget == D("5000")


def test_no_budget_figures_outside_an_approved_year_or_other_groupings(
    books: dict[str, Any],
) -> None:
    org = books["org"]
    next_year = commitments(org, by="account", date_to=dt.date(2027, 1, 31))
    assert next_year.budget is None and all(r.budget is None for r in next_year.rows)
    for by in ("supplier", "month"):
        grouped = commitments(org, by=by, date_to=JUNE)
        assert grouped.budget is None and all(r.remaining is None for r in grouped.rows)


def test_api_and_export_carry_the_remaining_budget(books: dict[str, Any]) -> None:
    client = Client()
    client.force_login(books["owner"])
    url = f"/api/v1/o/{books['org'].public_id}/reports/commitments"
    screen = client.get(url, {"by": "account", "to": "2026-06-30"}).json()
    assert screen["budget"]["name"] == "FY2026 operating"
    row = next(r for r in screen["rows"] if r["label"].startswith(books["expense"].code))
    assert row["remaining"] == "9750.00"
    exported = client.get(url, {"by": "account", "to": "2026-06-30", "export": "csv"})
    rows = list(csv.reader(io.StringIO(exported.content.decode("utf-8-sig"))))
    assert rows[0][4:] == ["Budget", "Spent to date", "Remaining budget"]
    first = next(r for r in rows if r[0].startswith(books["expense"].code))
    assert first[4:] == ["12000.00", "2000.00", "9750.00"]
