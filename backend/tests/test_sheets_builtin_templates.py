"""L-03-T07 — built-in templates: lead schedule, bank / AR / AP rec, CCA continuity, loan
continuity, book reconciliation.

Acceptance (data validation): each template, instantiated for fiscal 2026 on a fixture with the
Canadian chart, ties to its report — the trial balance (per group, per account), the CCA schedule
and the fixed-asset continuity, the book reconciliation summary. Also: the templates are created
once and republished only when their content changes; the gallery lists them.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.assets.continuity import continuity
from numo9.ledger.models import Account, Book
from numo9.ledger.trial_balance import trial_balance
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.reports.book_reconciliation import book_reconciliation
from numo9.sheets.builtin_templates import BUILTINS, all_builtins, ensure_builtin_templates
from numo9.sheets.instantiate import instantiate
from numo9.sheets.models import CellData, SheetTemplate
from numo9.tenancy.context import org_context
from tests.cca_helpers import pool
from tests.depreciation_helpers import registered_asset
from tests.finance_helpers import car_loan, chart_org
from tests.journal_helpers import people
from tests.ledger_helpers import post_for_test

pytestmark = pytest.mark.django_db

D = Decimal
START, END = dt.date(2026, 1, 1), dt.date(2026, 12, 31)


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org("Refined Interiors Inc.")
    who = people(org)
    loan = car_loan(org)
    with org_context(org):
        acc = {a.code: a for a in Account.objects.all()}

        def post(day: dt.date, *lines: tuple[str, str, str, str]) -> None:
            post_for_test(
                JournalSpec(
                    date=day,
                    lines=tuple(
                        LineSpec(
                            acc[code] if code != "loan" else loan.loan_account,
                            debit=D(dr or "0"),
                            credit=D(cr or "0"),
                            book=book or Book.BOTH,
                        )
                        for code, dr, cr, book in lines
                    ),
                )
            )

        post(dt.date(2025, 6, 1), ("1000", "1000.00", "", ""), ("3000", "", "1000.00", ""))
        post(
            dt.date(2026, 3, 15),
            ("1100", "11300.00", "", ""),
            ("4000", "", "10000.00", ""),
            ("2100", "", "1300.00", ""),
        )
        post(dt.date(2026, 4, 2), ("1000", "5000.00", "", ""), ("1100", "", "5000.00", ""))
        post(dt.date(2026, 5, 9), ("6000", "2000.00", "", ""), ("2000", "", "2000.00", ""))
        post(
            END,
            ("6500", "1000.00", "", Book.ACCOUNTING),
            ("1611", "", "1000.00", Book.ACCOUNTING),
            ("6520", "1500.00", "", Book.TAX),
            ("1790", "", "1500.00", Book.TAX),
        )
        post(dt.date(2026, 11, 15), ("1000", "35000.00", "", ""), ("loan", "", "35000.00", ""))
        post(dt.date(2026, 12, 1), ("loan", "500.00", "", ""), ("1000", "", "500.00", ""))
        registered_asset(org)  # Furniture and fixtures, 10,000.00 in service 1 Jul 2026
        figures = {"opening_ucc": "8000.00", "max_cca": "1600.00", "claim": "1600.00"}
        pool(org, 2025, "8", closing_ucc="6400.00", **figures)
        pool(org, 2025, "10", closing_ucc="2100.00", opening_ucc="2100.00")
    ensure_builtin_templates()
    return {"org": org, "loan": loan, **who}


def sheet(ctx: dict[str, Any], key: str, book: str = "accounting") -> dict[str, Any]:
    version = SheetTemplate.objects.get(scope="builtin", key=key).current
    assert version is not None
    with org_context(ctx["org"]):
        made = instantiate(version, ctx["org"], period_start=START, period_end=END, book=book)
        assert made.unresolved == [], made.unresolved
        data = CellData.objects.get(worksheet=made.workbook.live_sheets().first())
    values: dict[str, Any] = {}
    for where, cell in data.cells.items():
        values[where] = cell.get("v") if isinstance(cell, dict) else cell
    return values


def money(value: Any) -> Decimal:
    return D(str(value)).quantize(D("0.01"))


def tb(ctx: dict[str, Any], book: str, day: dt.date) -> dict[str, Any]:
    with org_context(ctx["org"]):
        return {row.code: row for row in trial_balance(book, as_of=day).rows}


@pytest.mark.parametrize("book", [Book.ACCOUNTING, Book.TAX])
def test_lead_schedule_ties_to_the_trial_balance(ctx: dict[str, Any], book: str) -> None:
    values = sheet(ctx, "lead-schedule", book)
    for day, column in ((END, "E"), (dt.date(2025, 12, 31), "C")):
        by_type: dict[str, Decimal] = defaultdict(lambda: D("0.00"))
        for row in tb(ctx, book, day).values():
            by_type[row.type] += row.balance
        for i, kind in enumerate(("asset", "liability", "equity", "revenue", "expense"), start=6):
            assert money(values[f"{column}{i}"]) == by_type[kind], (column, kind)
    for i in range(6, 11):
        assert values[f"F{i}"] == 0  # prior + movement = balance
    assert values["E12"] == 0 and values["E13"] == 0
    assert values["B6"] == "1000:1850" and values["B10"] == "5000:7010"


def test_reconciliations_tie_to_their_control_accounts(ctx: dict[str, Any]) -> None:
    rows = tb(ctx, Book.ACCOUNTING, END)
    bank = sheet(ctx, "bank-reconciliation")
    assert money(bank["B6"]) == rows[bank["B5"]].balance == D("40500.00")
    ar = sheet(ctx, "ar-reconciliation")
    assert (ar["B5"], money(ar["B6"])) == ("1100", rows["1100"].balance)
    ap = sheet(ctx, "ap-reconciliation")
    assert (ap["B5"], money(ap["B6"])) == ("2000", -rows["2000"].balance)
    assert money(ap["B6"]) == D("2000.00") and money(ap["B8"]) == D("-2000.00")


def test_loan_continuity_ties_to_the_loan_account(ctx: dict[str, Any]) -> None:
    loan = ctx["loan"]
    values = sheet(ctx, "loan-continuity")
    rows = tb(ctx, Book.ACCOUNTING, END)
    assert values["B5"] == loan.loan_account.code
    assert money(values["B8"]) == -rows[loan.loan_account.code].balance == D("34500.00")
    assert (values["B6"], money(values["B7"]), values["B9"]) == (0, D("34500.00"), 0)


def test_cca_continuity_ties_to_the_schedule_and_the_register(ctx: dict[str, Any]) -> None:
    values = sheet(ctx, "cca-continuity", "tax")
    assert money(values["B6"]) == D("8500.00")  # Σ closing UCC of tax year 2025
    assert money(values["B8"]) == D("6400.00") and money(values["B9"]) == D("2100.00")
    assert values["B7"] == 0  # class 1: no pool
    with org_context(ctx["org"]):
        register = continuity(ctx["org"], END, END).total.nbv
    assert money(values["B14"]) == register == D("10000.00")
    assert money(values["B15"]) == D("1500.00")


def test_book_reconciliation_ties_to_the_report(ctx: dict[str, Any]) -> None:
    values = sheet(ctx, "book-reconciliation")
    with org_context(ctx["org"]):
        summary = book_reconciliation(ctx["org"], date_from=START, date_to=END).summary
    assert money(values["B8"]) == summary.accounting_net_income == D("7000.00")
    assert money(values["B10"]) == summary.tax_net_income == D("6500.00")
    assert money(values["B9"]) == summary.adjustments == D("-500.00")


def test_built_ins_are_created_once_and_listed(ctx: dict[str, Any]) -> None:
    ensure_builtin_templates()
    templates = SheetTemplate.objects.filter(scope="builtin")
    # the seven L-03 templates plus those other apps register (year-end T4 vs GL, N-08-T24)
    assert len(BUILTINS) == 7
    assert templates.count() == len(all_builtins())
    assert all(t.versions.count() == 1 for t in templates)
    client = Client()
    client.force_login(ctx["owner"])
    listed = client.get(f"/api/v1/o/{ctx['org'].public_id}/sheets/templates").json()
    assert sorted(t["name"] for t in listed["results"]) == sorted(b["name"] for b in all_builtins())
