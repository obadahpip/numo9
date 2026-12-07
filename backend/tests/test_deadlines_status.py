"""O-04-T11 — status resolver. Acceptance: on fixtures, every deadline's status matches its
source: filed from G-03 / G-04 mark-filed (period or return), paid from G-09 (and the period /
remittance paid marks), slips filed from N-08 filings, engagements done from O-02; otherwise
overdue exactly when now is past due_at (23:59:59 organisation time), due soon within 14 days."""

from __future__ import annotations

import datetime as dt
import zoneinfo
from decimal import Decimal
from typing import Any

import pytest

from numo9.deadlines.engine import regenerate
from numo9.deadlines.models import Deadline
from numo9.deadlines.status import current, time_status
from numo9.tax.filing_service import switch_frequency
from numo9.tax.models import FilingPeriod
from numo9.tenancy.context import org_context
from tests.deadline_helpers import seeded  # noqa: F401 - fixture
from tests.filing_helpers import registration
from tests.remittance_helpers import profile

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("seeded")]

day = dt.date
TODAY = day(2026, 6, 15)
NOW = dt.datetime(2026, 6, 15, 16, 0, tzinfo=dt.UTC)
TORONTO = zoneinfo.ZoneInfo("America/Toronto")


def _status(org: Any, **filters: Any) -> str:
    with org_context(org):
        return str(Deadline.objects.get(**filters).status)


def _regen(org: Any) -> dict[str, int]:
    return regenerate(org, now=NOW, today=TODAY)


@pytest.fixture
def quarterly() -> Any:
    reg = registration("Status Ltd.")
    with org_context(reg.organisation):
        switch_frequency(reg, "quarterly", day(2026, 1, 1), today=TODAY)
    return reg


def test_time_statuses_on_fixtures(quarterly: Any) -> None:
    org = quarterly.organisation
    _regen(org)
    assert _status(org, type="gst_hst_return", period_start=day(2026, 1, 1)) == "overdue"
    assert _status(org, type="gst_hst_return", period_start=day(2026, 4, 1)) == "upcoming"
    later = regenerate(org, now=dt.datetime(2026, 7, 20, 12, tzinfo=dt.UTC), today=day(2026, 7, 20))
    assert later["updated"] >= 2  # Q2 return + payment became due soon
    assert _status(org, type="gst_hst_return", period_start=day(2026, 4, 1)) == "due_soon"


def test_overdue_exactly_after_due_at_in_org_time_zone() -> None:
    due_at = dt.datetime.combine(day(2026, 7, 31), dt.time(23, 59, 59), tzinfo=TORONTO)
    just_before = dt.datetime(2026, 7, 31, 23, 59, 58, tzinfo=TORONTO)
    just_after = dt.datetime(2026, 8, 1, 0, 0, 0, tzinfo=TORONTO)
    assert time_status(due_at, just_before) == "due_soon"
    assert time_status(due_at, just_after) == "overdue"
    # 03:00 UTC on 1 Aug is still 31 Jul in Toronto: not overdue yet
    assert time_status(due_at, dt.datetime(2026, 8, 1, 3, 0, tzinfo=dt.UTC)) == "due_soon"
    assert time_status(due_at, dt.datetime(2026, 7, 1, tzinfo=dt.UTC)) == "upcoming"


def test_filed_from_mark_filed_and_paid_from_period(quarterly: Any) -> None:
    org = quarterly.organisation
    _regen(org)
    with org_context(org):
        FilingPeriod.objects.filter(registration=quarterly, start=day(2026, 1, 1)).update(
            status="filed"
        )
        FilingPeriod.objects.filter(registration=quarterly, start=day(2026, 4, 1)).update(
            status="paid"
        )
    _regen(org)
    assert _status(org, type="gst_hst_return", period_start=day(2026, 1, 1)) == "filed"
    assert _status(org, type="gst_hst_payment", period_start=day(2026, 1, 1)) == "overdue"
    assert _status(org, type="gst_hst_payment", period_start=day(2026, 4, 1)) == "paid"
    assert _status(org, type="gst_hst_return", period_start=day(2026, 4, 1)) == "upcoming"
    with org_context(org):
        row = Deadline.objects.get(type="gst_hst_return", period_start=day(2026, 1, 1))
    assert row.filed_at == NOW and row.paid_at is None


def test_filed_from_a_filed_return(quarterly: Any) -> None:
    from numo9.tax.models import TaxReturn

    org = quarterly.organisation
    with org_context(org):
        period = FilingPeriod.objects.get(registration=quarterly, start=day(2026, 1, 1))
        TaxReturn.objects.create(
            organisation=org,
            registration=quarterly,
            period=period,
            status="filed",
            filed_on=day(2026, 4, 20),
            confirmation_no="CRA-123",
        )
    _regen(org)
    assert _status(org, type="gst_hst_return", period_start=day(2026, 1, 1)) == "filed"


def test_paid_from_g09_obligations(quarterly: Any) -> None:
    from numo9.taxpayments.models import TaxObligation

    org = quarterly.organisation
    with org_context(org):
        TaxObligation.objects.create(
            organisation=org,
            kind="gst_hst",
            agency="cra",
            registration=quarterly,
            label="Q1",
            period_start=day(2026, 1, 1),
            period_end=day(2026, 3, 31),
            due_date=day(2026, 4, 30),
            amount_due=Decimal("500.00"),
            paid_elsewhere=Decimal("500.00"),
            source_type="tax.filingperiod",
            natural_key="gst_hst:q1",
        )
    _regen(org)
    with org_context(org):
        row = Deadline.objects.get(type="gst_hst_payment", period_start=day(2026, 1, 1))
    assert (row.status, row.paid_at) == ("paid", NOW)


def test_payroll_paid_from_n07() -> None:
    from numo9.remittances.models import Remittance
    from numo9.tenancy.models import Organisation

    org = Organisation.objects.create(name="Payroll Status Ltd.")
    prof = profile(org, "regular")
    with org_context(org):
        for month, status in ((4, "paid"), (5, "open")):
            Remittance.objects.create(
                organisation=org,
                profile=prof,
                registration=prof.registration,
                remitter_type="regular",
                period_start=day(2026, month, 1),
                period_end=day(2026, month, 28),
                nominal_due_date=day(2026, month + 1, 15),
                due_date=day(2026, month + 1, 15),
                amount=Decimal("100.00"),
                status=status,
            )
    _regen(org)
    assert _status(org, type="payroll_remittance", period_start=day(2026, 4, 1)) == "paid"
    assert _status(org, type="payroll_remittance", period_start=day(2026, 5, 1)) == "due_soon"


def test_engagement_done_and_current_status_at_read_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from numo9.practice import catalogue
    from numo9.practice.engagements import LineInput, create_engagement
    from numo9.practice.models import Engagement
    from tests.practice_helpers import EngagementWorld

    monkeypatch.setattr(catalogue, "today", lambda: day(2026, 6, 1))
    w = EngagementWorld()
    eng = create_engagement(
        w.firm, w.maple, user=w.sam, lines=[LineInput(w.year_end)], due_date=day(2026, 6, 20)
    )
    regenerate(w.maple, now=NOW, today=TODAY)
    with org_context(w.maple):
        row = Deadline.objects.get(type="engagement")
    assert row.status == "due_soon"
    later = dt.datetime(2026, 6, 25, tzinfo=dt.UTC)
    assert current(row, later) == "overdue"  # no regeneration needed to be overdue
    Engagement._base_manager.filter(pk=eng.pk).update(status="completed")
    regenerate(w.maple, now=later, today=day(2026, 6, 25))
    with org_context(w.maple):
        row.refresh_from_db()
    assert row.status == "filed" and current(row, later) == "filed"


def test_slips_filed_from_n08_filing() -> None:
    from numo9.tenancy.models import Organisation
    from numo9.yearend.models import SlipFiling, SlipYear
    from tests.remittance_helpers import rp_account

    org = Organisation.objects.create(name="Slips Ltd.")
    rp_account(org, effective_from=day(2025, 1, 1))
    with org_context(org):
        year = SlipYear.objects.create(organisation=org, tax_year=2025)
        SlipFiling.objects.create(
            organisation=org,
            slip_year=year,
            slip_type="t4",
            reference="AB12CD34",
            xml="<Submission/>",
            sha256="0" * 64,
        )
    _regen(org)
    assert _status(org, type="t4", period_start=day(2025, 1, 1)) == "filed"
    assert _status(org, type="t4", period_start=day(2026, 1, 1)) == "upcoming"
