"""G-04-T06 — the "Ready to file" checklist of a return. Acceptance: it lists the blockers —
an uncoded bank line, a draft invoice and a draft bill dated in the period, an open critical
exception, a return that doesn't tie out — and is ready once they are gone; warnings (books
changed since the return was calculated, an earlier period not filed, exception warnings) don't
block."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.assurance.models import ExceptionFinding
from numo9.banking.services import create_bank_account
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.tax import returns
from numo9.tax.return_checklist import checklist
from numo9.tenancy.context import org_context
from tests.bank_rule_helpers import statement_line
from tests.bill_helpers import bill
from tests.qst_helpers import period_of, quebec_books, sell
from tests.sales_helpers import draft

pytestmark = pytest.mark.django_db
day = dt.date


def failing(result: dict[str, object]) -> dict[str, tuple[str, int]]:
    return {
        i["code"]: (i["severity"], i["count"])
        for i in result["items"]  # type: ignore[attr-defined]
        if not i["ok"]
    }


def test_a_clean_period_is_ready() -> None:
    books = quebec_books()
    period = period_of(books["qst"], day(2026, 3, 1))
    sell(books, "100.00", "sales.QC.standard", day(2026, 3, 3))
    result = checklist(period, returns.prepare(period, books["owner"]))
    assert result["ready"] is True and result["difference"] == "0.00"
    # January and February are not filed yet: a warning, not a blocker
    assert failing(result) == {"earlier_unfiled": ("warning", 2)}
    assert [i["code"] for i in result["items"]][:5] == [
        "bank_uncoded",
        "draft_invoices",
        "draft_bills",
        "exceptions",
        "tie_out",
    ]


def test_it_lists_the_blockers() -> None:
    books = quebec_books("Pas Prêt Inc.")
    org = books["org"]
    period = period_of(books["qst"], day(2026, 1, 1))
    tax_return = returns.prepare(period, books["owner"])
    draft(books["sales"], [("1", "50.00", "sales.QC.standard")], province="QC",
          date=day(2026, 1, 9))  # fmt: skip
    bill(books, [("1", "20.00")], tax="purchase.QC.standard", date=day(2026, 1, 9))
    sell(books, "100.00", "sales.QC.standard", day(2026, 1, 12))  # after the return: changed
    with org_context(org):
        bank = create_bank_account(org, type="chequing", display_name="Desjardins")
        statement_line(org, bank, "-25.00", "Uncoded", date=day(2026, 1, 20))
        statement_line(org, bank, "-25.00", "Other month", date=day(2026, 2, 20))
        for severity, subject in (("critical", "a"), ("warning", "b"), ("critical", "c")):
            ExceptionFinding(
                organisation=org,
                rule_code="NEG_CASH",
                severity=severity,
                subject_type="ledger.Account",
                subject_id=subject,
            ).save()
        post_journal(
            JournalSpec(
                date=day(2026, 1, 31),
                narration="QST correction",
                lines=[
                    LineSpec(books["expense"], debit=Decimal("5.00")),
                    LineSpec(books["accounts"]["qst_payable"], credit=Decimal("5.00")),
                ],
            ),
            organisation=org,
            user=books["owner"],
        )
    result = checklist(period, tax_return)
    assert result["ready"] is False
    assert failing(result) == {
        "bank_uncoded": ("blocker", 1),
        "draft_invoices": ("blocker", 1),
        "draft_bills": ("blocker", 1),
        "exceptions": ("blocker", 2),
        "tie_out": ("blocker", 1),
        "exception_warnings": ("warning", 1),
        "changed": ("warning", 6),  # 101, 203, 205, 209, 213, 215
    }
    assert result["difference"] == "5.00"
    labels = {i["code"]: i for i in result["items"]}
    assert labels["draft_invoices"]["url"].endswith("/sales/invoices?status=draft")
    assert labels["bank_uncoded"]["label"]
