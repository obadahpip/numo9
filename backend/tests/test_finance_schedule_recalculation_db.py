"""FN-02-T10 — the recalculation service on stored schedules: a new version per event with its
reason; kept rows (dated before the event, posted) copied **byte for byte** — every column,
posted status and journal included; events stored with the payment they apply from and replayed
by later recalculations; a rate change joins the loan's timeline."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from django.db import connection

from numo9.audit.models import AuditEvent
from numo9.finance import schedules
from numo9.finance.disbursement import disburse
from numo9.finance.models import (
    Loan,
    LoanRateChange,
    LoanScheduleEvent,
    LoanScheduleLine,
    LoanScheduleVersion,
    ScheduleLineStatus,
)
from numo9.finance.schedule import ExtraPayment, PaymentHoliday, RateChange
from numo9.finance.status import activate
from numo9.tenancy.context import org_context
from tests.finance_helpers import car_loan, chart_org

pytestmark = pytest.mark.django_db

D = Decimal


def _active_loan() -> Loan:
    org = chart_org()
    return activate(disburse(car_loan(org)))


def _post(loan: Loan, *numbers: int) -> None:
    """Mark payments posted (to the disbursement journal — any posted entry will do here)."""
    with org_context(loan.organisation):
        for line in LoanScheduleLine.objects.filter(version__loan=loan, version__active=True):
            if line.n in numbers:
                line.status = ScheduleLineStatus.POSTED
                line.posted_journal = loan.disbursement_entry
                line.save()


def _raw(version: LoanScheduleVersion) -> list[tuple[object, ...]]:
    """Every stored column but the row's own id and version, straight from the table."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT n, due, date, opening, payment, interest, principal, closing, "
            "cumulative_interest, status, posted_journal_id, organisation_id "
            "FROM finance_loanscheduleline WHERE version_id = %s ORDER BY n",
            [version.pk],
        )
        return list(cursor.fetchall())


def test_initial_schedule_is_created_once() -> None:
    loan = _active_loan()
    first = schedules.ensure_schedule(loan)
    assert (first.version, first.reason, first.active) == (1, "Initial schedule", True)
    assert schedules.ensure_schedule(loan).pk == first.pk
    rows = schedules.stored_rows(first)
    assert len(rows) == 60 and rows[0].payment == D("692.88") and rows[-1].closing == 0


def test_extra_payment_keeps_posted_lines_byte_for_byte() -> None:
    loan = _active_loan()
    v1 = schedules.ensure_schedule(loan)
    _post(loan, 1, 2, 3)
    before = _raw(v1)
    result = schedules.commit(
        loan, ExtraPayment(dt.date(2027, 6, 1), D("5000.00")), "Bonus paid down", None
    )
    v2 = result.version
    assert v2 is not None and (v2.version, v2.reason, v2.active) == (2, "Bonus paid down", True)
    v1.refresh_from_db()
    assert not v1.active
    after = _raw(v2)
    assert result.kept == 6  # 1 Dec … 1 May are dated before 1 June
    assert after[: result.kept] == before[: result.kept]  # posted rows included, journal kept
    assert [row[9] for row in after[:3]] == ["posted"] * 3
    assert after[3][9] == "scheduled"
    seventh = after[6]
    assert seventh[4] == D("5692.88")  # payment + extra
    assert len(after) < len(before) and after[-1][7] == 0
    assert _raw(v1) == before  # the old version is untouched
    with org_context(loan.organisation):
        event = LoanScheduleEvent.objects.get(loan=loan)
    assert (event.kind, event.from_n, event.amount, event.version_id) == (
        "extra_payment",
        7,
        D("5000.00"),
        v2.pk,
    )
    with org_context(loan.organisation):
        assert AuditEvent.objects.filter(
            action="finance.loanscheduleversion.created", object_id=str(v2.public_id)
        ).exists()


def test_a_back_dated_event_starts_after_the_posted_lines() -> None:
    loan = _active_loan()
    schedules.ensure_schedule(loan)
    _post(loan, 1, 2, 3, 4)
    result = schedules.commit(
        loan, ExtraPayment(dt.date(2027, 1, 1), D("1000.00")), "Late notice", None
    )
    assert result.kept == 4 and result.event.from_n == 5
    rows = schedules.stored_rows(result.version)  # type: ignore[arg-type]
    assert rows[4].payment == D("1692.88")


def test_rate_change_joins_the_timeline_and_is_replayed() -> None:
    loan = _active_loan()
    schedules.ensure_schedule(loan)
    schedules.commit(
        loan,
        ExtraPayment(dt.date(2027, 3, 1), D("50.00"), recurring=True),
        "Extra 50 a month",
        None,
    )
    result = schedules.commit(
        loan, RateChange(dt.date(2028, 1, 1), D("0.0799")), "Lender notice", None
    )
    with org_context(loan.organisation):
        change = LoanRateChange.objects.get(loan=loan)
        event = LoanScheduleEvent.objects.get(loan=loan, kind="rate_change")
        numbers = [v.version for v in LoanScheduleVersion.objects.filter(loan=loan)]
    assert change.new_rate == D("7.9900") and change.effective_date == dt.date(2028, 1, 1)
    assert event.rate_change_id == change.pk and event.new_rate == D("7.9900")
    rows = schedules.stored_rows(result.version)  # type: ignore[arg-type]
    late = [row for row in rows if row.date >= dt.date(2028, 2, 1)]
    # the recurring extra of version 2 still applies in version 3
    assert all(row.principal > row.payment - row.interest - D("0.01") for row in late)
    assert late[0].payment == result.after.payments[-1] + D("50.00")
    assert rows[-1].closing == 0
    assert numbers == [1, 2, 3]


def test_payment_holiday_rows_are_skipped() -> None:
    loan = _active_loan()
    schedules.ensure_schedule(loan)
    result = schedules.commit(
        loan, PaymentHoliday(dt.date(2027, 4, 1), payments=1), "Seasonal", None
    )
    rows = schedules.stored_rows(result.version)  # type: ignore[arg-type]
    skipped = [row for row in rows if row.status == ScheduleLineStatus.SKIPPED]
    assert [row.n for row in skipped] == [5]
    assert skipped[0].payment == 0 and skipped[0].principal == -skipped[0].interest


def test_refusals() -> None:
    org = chart_org()
    draft = car_loan(org)
    with pytest.raises(schedules.RecalculationRefused, match="draft"):
        schedules.commit(draft, ExtraPayment(dt.date(2027, 1, 1), D("1.00")), "x", None)
    loan = activate(disburse(car_loan(org, reference="VL-2")))
    with pytest.raises(schedules.RecalculationRefused, match="Say why"):
        schedules.commit(loan, ExtraPayment(dt.date(2027, 1, 1), D("1.00")), "  ", None)
    with pytest.raises(schedules.RecalculationRefused, match="after the last payment"):
        schedules.commit(loan, ExtraPayment(dt.date(2035, 1, 1), D("1.00")), "x", None)
    # a draft still gets a preview (nothing saved)
    preview = schedules.preview(draft, ExtraPayment(dt.date(2027, 1, 1), D("100.00")))
    assert preview.kept == 0 and preview.after.lines[1].extra == D("100.00")
    with org_context(org):
        assert not LoanScheduleVersion.objects.filter(loan=draft).exists()


def test_terms_of_existing_and_revolving_loans() -> None:
    org = chart_org()
    existing = car_loan(
        org,
        is_existing=True,
        opening_balance=D("20000.00"),
        opening_balance_date=dt.date(2027, 6, 15),
        next_payment_date=dt.date(2027, 7, 1),
        remaining_payments=30,
    )
    terms = schedules.terms_for(existing)
    assert (terms.principal, terms.payments, terms.first_payment_date) == (
        D("20000.00"),
        30,
        dt.date(2027, 7, 1),
    )
    revolving = car_loan(
        org,
        reference="LOC-1",
        type="line_of_credit",
        is_revolving=True,
        daily_balance_basis=True,
        compounding="daily",
        payment_type="interest_only",
    )
    with pytest.raises(schedules.NotPeriodic, match="revolving"):
        schedules.terms_for(revolving)
