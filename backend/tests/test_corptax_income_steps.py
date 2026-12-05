"""G-08-T05 — steps 1–3: accounting NI, Schedule 1 adjustments by category (K-07), NI for tax.

T2 fixture ledger (corptax_helpers.t2_books): 180,000.00 + amortization 12,000.00 + meals
1,500.00 − CCA 15,000.00 = 178,500.00 = the tax book's net income."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.corptax.figures import PROVISION_SOURCE, ledger_figures
from numo9.corptax.steps import Adjustment, income_steps

from .asset_helpers import org_with_chart
from .corptax_helpers import journal, t2_books

pytestmark = pytest.mark.django_db
D = Decimal
START, END = dt.date(2026, 1, 1), dt.date(2026, 12, 31)


@pytest.fixture
def org() -> Any:
    books = org_with_chart()
    t2_books(books)
    return books


def test_pure_steps_split_and_sum() -> None:
    steps = income_steps(
        D("100.00"),
        [
            Adjustment("a", "A", "104", "addition", D("10.00")),
            Adjustment("b", "B", "403", "deduction", D("30.00")),
            Adjustment("z", "Z", "", "addition", D("0.00")),
        ],
    )
    assert [a.key for a in steps.additions] == ["a"] and [a.key for a in steps.deductions] == ["b"]
    assert steps.net_income_for_tax == D("80.00")
    assert steps.as_dict()["net_income_for_tax"] == "80.00"


def test_fixture_ni_for_tax(org: Any) -> None:
    figures = ledger_figures(org, START, END, 2026)
    steps = income_steps(figures.accounting_net_income, list(figures.adjustments))
    assert steps.accounting_net_income == D("180000.00")
    additions = {a.key: a for a in steps.additions}
    deductions = {a.key: a for a in steps.deductions}
    assert {k: a.amount for k, a in additions.items()} == {
        "amortization": D("12000.00"),
        "meals_entertainment": D("1500.00"),
    }
    assert additions["amortization"].schedule1_line == "104"
    assert additions["meals_entertainment"].journals  # sourced: the journal behind the line
    assert {k: a.amount for k, a in deductions.items()} == {"cca": D("15000.00")}
    assert steps.net_income_for_tax == D("178500.00") == figures.tax_book_net_income
    assert figures.reconciled and figures.provision_excluded == D("0")


def test_own_provision_is_left_out_other_tax_expense_added_back(org: Any) -> None:
    journal(
        org,
        [
            ("7000", "19883.01", "0", "accounting", "income_tax_expense"),
            ("2150", "0", "19883.01", "accounting"),
        ],
        date=END,
        source_type=PROVISION_SOURCE,
        source_id="v1",
    )
    figures = ledger_figures(org, START, END, 2026)
    assert figures.accounting_net_income == D("180000.00")
    assert figures.provision_excluded == D("19883.01")
    assert "income_tax_expense" not in {a.key for a in figures.adjustments}
    journal(
        org,
        [
            ("7000", "500.00", "0", "accounting", "income_tax_expense"),
            ("2150", "0", "500.00", "accounting"),
        ],
        date=END,
    )
    figures = ledger_figures(org, START, END, 2026)
    steps = income_steps(figures.accounting_net_income, list(figures.adjustments))
    assert steps.accounting_net_income == D("179500.00")
    assert {a.key: a.amount for a in steps.additions}["income_tax_expense"] == D("500.00")
    assert steps.net_income_for_tax == D("178500.00")


def test_unposted_cca_claim_is_a_pending_deduction() -> None:
    from .cca_helpers import full_claim_pools, ni_500

    books = org_with_chart("Full Claim Co.")
    ni_500(books)
    full_claim_pools(books)
    figures = ledger_figures(books, START, END, 2026)
    pending = [a for a in figures.adjustments if a.source == "cca_pending"]
    assert [(a.amount, a.schedule1_line, a.kind) for a in pending] == [
        (D("1800.00"), "403", "deduction")
    ]
    assert income_steps(
        figures.accounting_net_income, list(figures.adjustments)
    ).net_income_for_tax == D("-1300.00")
    assert figures.cca_posted is False
