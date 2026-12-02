"""G-04-T03 — the QST return's line calculators (FPZ-500, QST part): supplies, QST collectible,
adjustments, ITRs with the partial-recovery % of G-01, net QST. Acceptance: the fixture's lines
are correct — the June 2026 worked example (tests/qst_helpers.py) and the spec's §4 example
(docs/specs/qst-return-line-mapping.md) with the late adjustment, bad debt and instalment."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.reports.engine import registry
from numo9.tax import returns
from numo9.tax.models import TaxError
from numo9.tax.return_forms import form_for_period
from numo9.tax.return_lines import CALCULATORS, qst_lines, regular_lines
from numo9.tenancy.context import org_context
from tests.qst_helpers import JUNE, buy, june_qst_books, period_of, quebec_books, sell

pytestmark = pytest.mark.django_db
D = Decimal


def text(lines: dict[str, Decimal]) -> dict[str, str]:
    return {k: f"{v:.2f}" for k, v in lines.items()}


def test_the_june_fixture_lines() -> None:
    books = june_qst_books()
    with org_context(books["org"]):
        lines = qst_lines(books["period"])
    assert text(lines) == {
        "101": "1200.00",  # 1,000 taxable + 200 zero-rated; not the exempt or the Ontario sale
        "203": "99.75",
        "204": "0.00",
        "205": "99.75",
        "206": "44.89",  # 39.90 + half of 9.98 (meals, 50 %)
        "207": "0.00",
        "208": "44.89",
        "209": "54.86",
        "210": "0.00",
        "211": "0.00",
        "212": "0.00",
        "213": "54.86",
        "214": "0.00",
        "215": "54.86",
    }
    # line 203 = the tax summary's QST collected; line 206 = its QST recoverable
    summary = registry.get("tax_summary").run(
        books["org"],
        {"date_from": JUNE[0].isoformat(), "date_to": JUNE[1].isoformat(), "kind": "qst"},
    )
    assert summary.totals[0].values[1] == lines["205"] - lines["204"]


def test_qst_never_reaches_the_gst34_and_gst_never_the_qst_return() -> None:
    books = june_qst_books("Deux Taxes Inc.")
    with org_context(books["org"]):
        gst = regular_lines(books["gst_period"])
    # GST 50.00 (QC) + HST 39.00 (ON) collected; ITCs 20.00 + 2.50 (meals 50 % of 5.00)
    assert (gst["103"], gst["106"]) == (D("89.00"), D("22.50"))
    assert gst["101"] == D("1500.00")  # the Ontario HST sale is a GST/HST supply


def test_partial_itr_by_tax_code() -> None:
    """``purchase.QC.standard.itc50`` on an ordinary account: half the QST is an ITR."""
    books = quebec_books("Traiteur Mile-End Inc.")
    day = dt.date(2026, 3, 5)
    buy(books, "200.00", "purchase.QC.standard.itc50", day, "R-1")
    with org_context(books["org"]):
        lines = qst_lines(period_of(books["qst"], day))
    assert lines["206"] == D("9.98")  # QST 19.95 × 50 %, cents half up
    assert lines["209"] == D("-9.98") and lines["214"] == D("9.98")


def test_a_gst_only_line_is_not_a_qst_supply() -> None:
    books = quebec_books("TPS seulement Inc.")
    day = dt.date(2026, 2, 3)
    sell(books, "1000.00", "sales.QC.standard", day)
    sell(books, "100.00", "sales.QC.gst", day)
    with org_context(books["org"]):
        lines = qst_lines(period_of(books["qst"], day))
    assert (lines["101"], lines["203"]) == (D("1000.00"), D("99.75"))


def test_the_spec_worked_example_entries_and_a_late_increase() -> None:
    """Spec §4: 10,000.00 + QST 997.50; purchases with QST 399.00; a late increase of 19.95
    (a sale of 200.00 dated in the filed May period); a bad debt 9.98 (typed on 207);
    instalment 100.00 (210) → 215 = 508.47."""
    books = quebec_books("Exemple RQ Inc.")
    org, owner, adviser = books["org"], books["owner"], books["adviser"]
    may = period_of(books["qst"], dt.date(2026, 5, 1))
    june = period_of(books["qst"], dt.date(2026, 6, 1))
    filed = returns.prepare(may, owner)
    returns.file(returns.review(filed, adviser), owner, confirmation_no="RQ-0501")
    with returns.late_adjustments():
        sell(books, "200.00", "sales.QC.standard", dt.date(2026, 5, 20))
    sell(books, "10000.00", "sales.QC.standard", dt.date(2026, 6, 12))
    buy(books, "4000.00", "purchase.QC.standard", dt.date(2026, 6, 12), "P-1")
    draft = returns.prepare(june, owner)
    assert draft.lines["204"] == "19.95"  # carried from May
    draft = returns.recalculate(draft, owner, entries={"207": "9.98", "210": "100.00"})
    got = {k: v for k, v in draft.lines.items() if k != "entries"}
    assert got == {
        "101": "10000.00",
        "203": "997.50",
        "204": "19.95",
        "205": "1017.45",
        "206": "399.00",
        "207": "9.98",
        "208": "408.98",
        "209": "608.47",
        "210": "100.00",
        "211": "0.00",
        "212": "100.00",
        "213": "508.47",
        "214": "0.00",
        "215": "508.47",
    }
    assert draft.lines["entries"] == {"207": "9.98", "210": "100.00"}
    with org_context(org):
        assert form_for_period(june).code == "FPZ-500"


def test_a_typed_amount_on_a_total_line_is_ignored() -> None:
    books = quebec_books("Saisie Inc.")
    period = period_of(books["qst"], dt.date(2026, 4, 1))
    draft = returns.prepare(period, books["owner"])
    again = returns.recalculate(draft, books["owner"], entries={"209": "5.00", "211": "3.00"})
    assert again.lines["209"] == "0.00" and again.lines["214"] == "3.00"
    assert again.lines["entries"] == {"211": "3.00"}


def test_the_quick_method_is_refused_for_qst() -> None:
    books = quebec_books("Rapide Inc.")
    period = period_of(books["qst"], dt.date(2026, 4, 1))
    with pytest.raises(TaxError) as refused:
        returns.prepare(period, books["owner"], method="quick")
    assert refused.value.code == "tax.return.method"


def test_every_form_source_has_a_calculator() -> None:
    from numo9.tax.models import ReturnLine

    sources = set(
        ReturnLine.objects.filter(kind="amount").values_list("source", flat=True).distinct()
    )
    assert sources and sources <= set(CALCULATORS)
