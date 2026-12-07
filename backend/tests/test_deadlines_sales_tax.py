"""O-04-T04 — GST/HST and QST deadlines from the G-03a filing periods. Acceptance: a fixture
organisation filing quarterly that switches to monthly from 1 July gets exactly the right set —
the two quarters (Q1, Q2) then one month at a time, a return and a payment per period, each due
one month after the period ends and rolled off weekends and holidays; annual filers get the
three-month due date and four instalments; nothing after a stop (G-03b)."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from numo9.accounts.models import User
from numo9.deadlines.generators import Context, sales_tax
from numo9.tax.filing_service import switch_frequency
from numo9.tax.stop_restart import stop
from numo9.tenancy.context import org_context
from tests.deadline_helpers import seeded  # noqa: F401 - fixture
from tests.filing_helpers import registration

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("seeded")]

day = dt.date
TODAY = day(2026, 6, 15)


def _plan(reg: Any, today: dt.date = TODAY) -> list[Any]:
    with org_context(reg.organisation):
        return sales_tax(Context.of(reg.organisation, today))


def _by_type(rows: list[Any], type_: str) -> list[tuple[str, str, str]]:
    return [
        (r.period_start.isoformat(), r.period_end.isoformat(), r.due_date.isoformat())
        for r in sorted(rows, key=lambda r: (r.period_start, r.natural_key))
        if r.type == type_
    ]


def test_quarterly_to_monthly_switch_from_1_july() -> None:
    reg = registration("Switch Ltd.")
    with org_context(reg.organisation):
        switch_frequency(reg, "quarterly", day(2026, 1, 1), today=TODAY)
        switch_frequency(reg, "monthly", day(2026, 7, 1), approval_ref="CRA-2026-77", today=TODAY)
    rows = _plan(reg)
    returns = _by_type(rows, "gst_hst_return")
    assert returns[:8] == [
        ("2026-01-01", "2026-03-31", "2026-04-30"),
        ("2026-04-01", "2026-06-30", "2026-07-31"),
        ("2026-07-01", "2026-07-31", "2026-08-31"),
        ("2026-08-01", "2026-08-31", "2026-10-01"),  # 30 Sep = Truth and Reconciliation Day
        ("2026-09-01", "2026-09-30", "2026-11-02"),  # 31 Oct is a Saturday
        ("2026-10-01", "2026-10-31", "2026-11-30"),
        ("2026-11-01", "2026-11-30", "2026-12-31"),
        ("2026-12-01", "2026-12-31", "2027-02-01"),  # 31 Jan 2027 is a Sunday
    ]
    # after the switch, every period is a month; no quarter starts on or after 1 July
    later = [r for r in returns if r[0] >= "2026-07-01"]
    assert all(r[0][:7] == r[1][:7] for r in later)
    assert _by_type(rows, "gst_hst_payment") == returns  # payment due with the return
    assert len({r.natural_key for r in rows}) == len(rows)  # one row per natural key
    first = next(r for r in rows if r.type == "gst_hst_return")
    assert first.natural_key == (
        f"{reg.organisation.public_id}:gst_hst_return:{reg.public_id}:2026-01-01"
    )
    rolled = next(r for r in rows if r.due_date == day(2026, 10, 1))
    assert rolled.nominal_due_date == day(2026, 9, 30)
    assert rolled.details["rolled"]["skipped"][0]["reason"] == (
        "National Day for Truth and Reconciliation"
    )
    assert rolled.due_at.isoformat() == "2026-10-01T23:59:59-04:00"  # org time zone, end of day
    assert not [r for r in rows if r.type.startswith("qst")]


def test_annual_filer_three_months_and_instalments() -> None:
    reg = registration("Annual Ltd.", start=day(2026, 1, 1))
    with org_context(reg.organisation):
        switch_frequency(reg, "annual", day(2026, 1, 1), today=TODAY)
    rows = [r for r in _plan(reg) if r.period_start and r.period_start.year == 2026]
    assert _by_type(rows, "gst_hst_return") == [("2026-01-01", "2026-12-31", "2027-03-31")]
    payments = _by_type(rows, "gst_hst_payment")
    assert payments == [
        ("2026-01-01", "2026-12-31", "2027-03-31"),  # the year's balance
        ("2026-01-01", "2026-03-31", "2026-04-30"),  # instalment 1
        ("2026-04-01", "2026-06-30", "2026-07-31"),
        ("2026-07-01", "2026-09-30", "2026-11-02"),
        ("2026-10-01", "2026-12-31", "2027-02-01"),
    ]
    suffixes = sorted(r.natural_key.rsplit(":", 1)[1] for r in rows if "instalment" in r.details)
    assert suffixes == ["i1", "i2", "i3", "i4"]


def test_qst_rolls_on_quebec_holidays() -> None:
    reg = registration("Québec inc.", kind="qst")
    with org_context(reg.organisation):
        switch_frequency(reg, "monthly", day(2026, 1, 1), today=TODAY)
    rows = _plan(reg)
    may = next(r for r in rows if r.type == "qst_return" and r.period_start == day(2026, 4, 1))
    assert may.due_date == day(2026, 6, 1)  # April period: 31 May 2026 is a Sunday
    assert {r.type for r in rows} == {"qst_return", "qst_payment"}


def test_stub_period_and_no_deadlines_after_stop() -> None:
    reg = registration("Stop Ltd.", start=day(2026, 2, 15))
    dana = User.objects.create_user("dana@stop.ca", name="Dana Lee")
    with org_context(reg.organisation):
        switch_frequency(reg, "quarterly", day(2026, 2, 15), today=TODAY)
        stop(reg, day(2026, 8, 31), "small_supplier", user=dana, today=TODAY)
    returns = _by_type(_plan(reg), "gst_hst_return")
    assert returns == [
        ("2026-02-15", "2026-03-31", "2026-04-30"),  # stub from the registration date
        ("2026-04-01", "2026-06-30", "2026-07-31"),
        ("2026-07-01", "2026-08-31", "2026-10-01"),  # cut at the stop; 30 Sep is a holiday
    ]
