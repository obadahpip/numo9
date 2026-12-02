"""G-04-T05 — mark filed, period lock and late adjustments for the QST return, by the G-03
services (prepare → review → file, amend, late adjustments). Acceptance: a filed QST period
refuses a back-dated document without the late-adjustment flag; with it, the document posts and
its QST is carried to the next open QST period (line 204 / 207); the GST/HST registration's
periods are untouched; an HST-only document dated in a filed QST month posts on the open
GST/HST quarter."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from numo9.audit.models import AuditEvent
from numo9.orgsettings.locks import LockedPeriod
from numo9.sales.period_checks import PeriodRefused
from numo9.tax import returns
from numo9.tax.models import FilingPeriod, LateAdjustment, PeriodStatus, TaxError
from numo9.tax.return_lines import regular_lines
from numo9.tenancy.context import org_context
from tests.qst_helpers import buy, period_of, quebec_books, sell

pytestmark = pytest.mark.django_db
day = dt.date


def file_qst(books: dict[str, Any], period: FilingPeriod, number: str = "RQ-1") -> Any:
    draft = returns.prepare(period, books["owner"])
    reviewed = returns.review(draft, books["adviser"])
    return returns.file(reviewed, books["owner"], confirmation_no=number, filed_on=day(2026, 5, 20))


def test_mark_filed_locks_the_qst_period_and_leaves_gst_alone() -> None:
    books = quebec_books()
    april = period_of(books["qst"], day(2026, 4, 1))
    sell(books, "1000.00", "sales.QC.standard", day(2026, 4, 9))
    filed = file_qst(books, april, "RQ-2026-04")
    assert (filed.status, filed.confirmation_no, filed.filed_on) == (
        "filed",
        "RQ-2026-04",
        day(2026, 5, 20),
    )
    assert filed.lines["203"] == "99.75"
    with org_context(books["org"]):
        april.refresh_from_db()
        assert april.status == PeriodStatus.FILED
        assert AuditEvent.objects.filter(action="tax.return.filed").exists()
        gst_q2 = period_of(books["gst"], day(2026, 4, 1))
        assert gst_q2.status != PeriodStatus.FILED  # the GST/HST quarter stays open
    with pytest.raises(TaxError) as refused:
        returns.prepare(april, books["owner"])
    assert refused.value.code == "tax.return.already_filed"
    with pytest.raises(TaxError):  # the confirmation number is required
        returns.file(
            returns.review(
                returns.prepare(period_of(books["qst"], day(2026, 5, 1)), books["owner"]),
                books["adviser"],
            ),
            books["owner"],
            confirmation_no=" ",
        )


def test_filed_period_refuses_a_back_dated_document_without_the_flag() -> None:
    books = quebec_books("Verrou TVQ Inc.")
    april = period_of(books["qst"], day(2026, 4, 1))
    may = period_of(books["qst"], day(2026, 5, 1))
    file_qst(books, april)
    with pytest.raises((PeriodRefused, LockedPeriod)) as refused:  # the invoice check names it
        sell(books, "200.00", "sales.QC.standard", day(2026, 4, 20))
    assert "QST" in str(refused.value)
    with pytest.raises(LockedPeriod):  # the bill: refused by the Tax lock at posting
        buy(books, "100.00", "purchase.QC.standard", day(2026, 4, 21), "L-0")
    # with the flag: posts on its own date, its QST carried to May (the next open QST period)
    with returns.late_adjustments():
        invoice = sell(books, "200.00", "sales.QC.standard", day(2026, 4, 20))
        buy(books, "100.00", "purchase.QC.standard", day(2026, 4, 21), "L-1")
    assert invoice.date == day(2026, 4, 20)
    with org_context(books["org"]):
        rows = list(LateAdjustment.objects.order_by("line"))
    assert [(r.registration_id, r.filed_period_id, r.target_period_id) for r in rows] == [
        (books["qst"].pk, april.pk, may.pk),
        (books["qst"].pk, april.pk, may.pk),
    ]
    assert [(r.line, str(r.amount)) for r in rows] == [("104", "19.95"), ("107", "9.98")]
    draft = returns.prepare(may, books["owner"])
    assert (draft.lines["204"], draft.lines["207"]) == ("19.95", "9.98")
    listed = returns.late_adjustment_rows(may)
    assert sorted((r["return_line"], r["amount"]) for r in listed) == [
        ("204", "19.95"),
        ("207", "9.98"),
    ]
    # their GST went on the open GST/HST quarter as ordinary tax: no GST late adjustment
    with org_context(books["org"]):
        gst = regular_lines(period_of(books["gst"], day(2026, 4, 1)))
    assert (str(gst["103"]), str(gst["106"]), str(gst["104"])) == ("10.00", "5.00", "0.00")


def test_a_reviewed_return_takes_late_adjustments_on_its_qst_lines() -> None:
    books = quebec_books("Révisé Inc.")
    april = period_of(books["qst"], day(2026, 4, 1))
    may = period_of(books["qst"], day(2026, 5, 1))
    file_qst(books, april)
    reviewed = returns.review(returns.prepare(may, books["owner"]), books["adviser"])
    with returns.late_adjustments():
        sell(books, "200.00", "sales.QC.standard", day(2026, 4, 20))
    with org_context(books["org"]):
        reviewed.refresh_from_db()
    assert reviewed.lines["204"] == "19.95" and "104" not in reviewed.lines


def test_hst_only_bill_in_a_filed_qst_month_goes_on_the_open_gst_quarter() -> None:
    books = quebec_books("Fournisseur Ontario Inc.")
    january = period_of(books["qst"], day(2026, 1, 1))
    file_qst(books, january)
    with pytest.raises(LockedPeriod):  # the Tax lock (moved by the QST filing) still applies
        buy(books, "100.00", "purchase.ON.standard", day(2026, 1, 25), "ON-1")
    with returns.late_adjustments():  # not late for GST/HST: posts on Q1 as ordinary tax
        buy(books, "100.00", "purchase.ON.standard", day(2026, 1, 25), "ON-2")
    with org_context(books["org"]):
        assert not LateAdjustment.objects.exists()
        q1 = regular_lines(period_of(books["gst"], day(2026, 1, 1)))
    assert str(q1["106"]) == "13.00"


def test_amending_a_filed_qst_return_leaves_the_late_adjustment_where_it_is() -> None:
    books = quebec_books("Modifiée Inc.")
    april = period_of(books["qst"], day(2026, 4, 1))
    may = period_of(books["qst"], day(2026, 5, 1))
    sell(books, "100.00", "sales.QC.standard", day(2026, 4, 2))
    filed = file_qst(books, april)
    with returns.late_adjustments():
        sell(books, "200.00", "sales.QC.standard", day(2026, 4, 20))
    amendment = returns.amend(filed, books["adviser"], "Late sale of 20 April")
    with org_context(books["org"]):
        amendment = returns.recalculate(amendment, books["adviser"])
    assert amendment.version == 2 and amendment.lines["203"] == "9.98"  # not the late 19.95
    assert returns.prepare(may, books["owner"]).lines["204"] == "19.95"
    filed2 = returns.file(
        returns.review(amendment, books["owner"]), books["adviser"], confirmation_no="RQ-1A"
    )
    with org_context(books["org"]):
        filed.refresh_from_db()
    assert (filed.status, filed2.status) == ("amended", "filed")
