"""G-04-T04 — the QST return ties out to the QST payable / QST ITR control accounts. Acceptance:
difference 0.00 on the fixture (tests/qst_helpers.py, June 2026), also with a late adjustment
carried in and out; a journal straight to QST payable shows as the difference and is named; the
GST/HST return ties out by the same check."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.tax import returns
from numo9.tax.return_tieout import tie_out
from numo9.tenancy.context import org_context
from tests.qst_helpers import june_qst_books, period_of, quebec_books, sell

pytestmark = pytest.mark.django_db
D = Decimal


def figures(result: dict[str, object]) -> dict[str, tuple[str, str, str]]:
    return {r["key"]: (r["gl"], r["worksheet"], r["difference"]) for r in result["rows"]}  # type: ignore[attr-defined]


def test_the_june_fixture_ties_to_the_qst_control_accounts() -> None:
    books = june_qst_books()
    result = tie_out(books["period"])
    assert figures(result) == {
        "control:qst_payable": ("99.75", "99.75", "0.00"),
        "control:qst_itr": ("44.89", "44.89", "0.00"),
        "late": ("0.00", "0.00", "0.00"),
    }
    assert result["difference"] == "0.00" and result["ties"] is True
    assert [r["line"] for r in result["rows"]] == ["203", "206", "204 − 207"]
    assert result["basis"] == "accrual"


def test_the_gst_return_ties_out_by_the_same_check() -> None:
    books = june_qst_books("Deux Registres Inc.")
    result = tie_out(books["gst_period"])
    assert figures(result)["control:gst_hst_payable"] == ("89.00", "89.00", "0.00")
    assert figures(result)["control:itc_receivable"] == ("22.50", "22.50", "0.00")
    assert result["ties"] is True


def test_a_journal_straight_to_qst_payable_is_the_difference_and_is_named() -> None:
    books = june_qst_books("Écriture Directe Inc.")
    org = books["org"]
    with org_context(org):
        entry = post_journal(
            JournalSpec(
                date=dt.date(2026, 6, 30),
                narration="QST correction",
                lines=[
                    LineSpec(books["expense"], debit=D("10.00")),
                    LineSpec(books["accounts"]["qst_payable"], credit=D("10.00")),
                ],
            ),
            organisation=org,
            user=books["owner"],
        )
    result = tie_out(books["period"])
    payable = next(r for r in result["rows"] if r["key"] == "control:qst_payable")
    assert (payable["gl"], payable["worksheet"], payable["difference"]) == (
        "109.75",
        "99.75",
        "10.00",
    )
    assert [j["entry"] for j in payable["journals"]] == [str(entry.public_id)]
    assert result["difference"] == "10.00" and result["ties"] is False


def test_late_adjustments_tie_in_the_period_that_carries_them() -> None:
    """May is filed; a sale dated 20 May posted as a late adjustment: its QST is on June's line
    204. May's tie-out leaves it out of May's GL movement; June's counts it as carried in."""
    books = quebec_books("Ajustement Tardif Inc.")
    owner, adviser = books["owner"], books["adviser"]
    may = period_of(books["qst"], dt.date(2026, 5, 1))
    june = period_of(books["qst"], dt.date(2026, 6, 1))
    sell(books, "100.00", "sales.QC.standard", dt.date(2026, 5, 5))
    filed = returns.prepare(may, owner)
    returns.file(returns.review(filed, adviser), owner, confirmation_no="RQ-1")
    with returns.late_adjustments():
        sell(books, "200.00", "sales.QC.standard", dt.date(2026, 5, 20))
    sell(books, "1000.00", "sales.QC.standard", dt.date(2026, 6, 3))
    assert figures(tie_out(may))["control:qst_payable"] == ("9.98", "9.98", "0.00")
    june_result = tie_out(june)
    assert figures(june_result) == {
        "control:qst_payable": ("99.75", "99.75", "0.00"),
        "control:qst_itr": ("0.00", "0.00", "0.00"),
        "late": ("19.95", "19.95", "0.00"),
    }
    assert june_result["ties"] is True
