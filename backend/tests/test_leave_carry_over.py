"""M-03-T06 — the year-end carry-over job (cap, expiry) on Celery beat.

Acceptance: runs once per year end (idempotent: dispatch, job key, redelivery, second run); the
cap is applied. Also: no cap / cap 0 / negative balance, entries after the year end ignored, the
new year's grants, expiry of unused carried days, each organisation on its own date, the beat
schedule.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.conf import settings

from numo9.jobs.models import JobRun, JobStatus
from numo9.leave import ledger
from numo9.leave.carry_over import close_year, dispatch, expire_due, expiry_date
from numo9.leave.models import EntryKind, LeaveEntry, LeaveYearEnd
from numo9.leave.tasks import carry_over_job, expire_carried_job
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.job_helpers import deliver
from tests.leave_helpers import employee, policy

pytestmark = pytest.mark.django_db
D = Decimal
d = dt.date
DEC31 = d(2026, 12, 31)
JUNE30 = d(2026, 6, 30)
#: 1 Jan 2027, 15:00 UTC — 10:00 in Toronto: the year due is 2026.
NOW = dt.datetime(2027, 1, 1, 15, 0, tzinfo=dt.UTC)


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def accrue(org: Organisation, w: Any, p: Any, days: str, day: dt.date = JUNE30) -> None:
    with org_context(org):
        ledger.post(w, p, EntryKind.ACCRUAL, effective_date=day, days=D(days))


def carry_entry(org: Organisation, w: Any, p: Any, year: int = 2026) -> LeaveEntry:
    with org_context(org):
        found: LeaveEntry = LeaveEntry.objects.get(
            worker=w, policy=p, source_key=f"carry_over:{year}"
        )
        return found


def test_the_cap_is_applied_once(org: Organisation) -> None:
    w = employee(org, hire_date=d(2020, 1, 6))
    p = policy(org, carry_over_cap_days=D("5"), carry_over_expiry_months=3)
    accrue(org, w, p, "8")
    accrue(org, w, p, "2", d(2027, 1, 8))  # next year's: not part of 2026
    result = close_year(org, 2026)
    assert result == {"status": "closed", "year": 2026, "capped": 1}
    entry = carry_entry(org, w, p)
    assert (entry.effective_date, entry.days, entry.hours) == (DEC31, D("-3"), D("-22.50"))
    assert entry.expires_on == d(2027, 3, 31)
    assert entry.detail == {
        "year": 2026,
        "balance": "8.0000",
        "cap": "5.00",
        "carried": "5.0000",
        "forfeited": "3.0000",
    }
    with org_context(org):
        assert ledger.balance(w, p, as_of=DEC31).days == D("5")
        assert ledger.balance(w, p).days == D("7")
        # a second run: the year is closed, nothing posted
        assert close_year(org, 2026) == {"status": "already_closed", "year": 2026}
        assert LeaveEntry.objects.filter(kind=EntryKind.CARRY_OVER).count() == 1
        assert LeaveYearEnd.objects.get(year=2026).result["capped"] == 1


@pytest.mark.parametrize(
    ("cap", "held", "kept", "lost"),
    [
        (None, "12", "12", "0"),  # no cap: everything is carried (zero entry records it)
        (D("0"), "4", "0", "4"),  # cap 0: nothing is carried
        (D("5"), "-2", "-2", "0"),  # a negative balance is carried as is
        (D("5"), "5", "5", "0"),  # exactly the cap
    ],
)
def test_cap_variants(org: Organisation, cap: Any, held: str, kept: str, lost: str) -> None:
    w = employee(org, hire_date=d(2020, 1, 6))
    p = policy(org, carry_over_cap_days=cap, carry_over_expiry_months=6)
    with org_context(org):
        kind = EntryKind.ACCRUAL if D(held) >= 0 else EntryKind.TAKEN
        ledger.post(w, p, kind, effective_date=d(2026, 5, 1), days=D(held))
    close_year(org, 2026)
    entry = carry_entry(org, w, p)
    assert entry.days == -D(lost) and entry.detail["carried"] == f"{D(kept):.4f}"
    assert (entry.expires_on is not None) is (D(kept) > 0)
    with org_context(org):
        assert ledger.balance(w, p, as_of=DEC31).days == D(kept)


def test_the_new_years_grants_are_made(org: Organisation) -> None:
    sick = policy(org, name="Sick (Ontario)", leave_type="sick", accrual_method="annual_grant")
    w = employee(org, hire_date=d(2020, 1, 6))
    employee(
        org,
        hire_date=d(2020, 1, 6),
        type="contractor",
        legal_first_name="Ira",
        email="ira@example.ca",
    )
    result = close_year(org, 2026)
    assert result["granted"] == 1
    with org_context(org):
        entry = LeaveEntry.objects.get(worker=w, policy=sick)
        assert (entry.effective_date, entry.days, entry.source_key) == (
            d(2027, 1, 1),
            D("3"),
            "grant:2027",
        )


def test_unused_carried_days_lapse_at_the_expiry_date(org: Organisation) -> None:
    w = employee(org, hire_date=d(2020, 1, 6))
    used_all = employee(
        org, hire_date=d(2020, 1, 6), legal_first_name="Raj", email="raj@example.ca"
    )
    p = policy(org, carry_over_cap_days=D("5"), carry_over_expiry_months=3)
    accrue(org, w, p, "8")
    accrue(org, used_all, p, "4")
    close_year(org, 2026)
    with org_context(org):
        ledger.post(w, p, EntryKind.TAKEN, effective_date=d(2027, 2, 15), days=D("-2"))
        ledger.post(used_all, p, EntryKind.TAKEN, effective_date=d(2027, 3, 1), days=D("-4"))
        ledger.post(w, p, EntryKind.ACCRUAL, effective_date=d(2027, 3, 26), days=D("1"))
    assert expire_due(org, d(2027, 3, 31)) == {"expired": 0, "used": 0, "existing": 0}  # not yet
    assert expire_due(org, d(2027, 4, 1)) == {"expired": 1, "used": 1, "existing": 0}
    with org_context(org):
        lapsed = LeaveEntry.objects.get(worker=w, kind=EntryKind.EXPIRY)
        assert (lapsed.effective_date, lapsed.days) == (d(2027, 3, 31), D("-3"))  # 5 − 2 used
        assert LeaveEntry.objects.get(worker=used_all, kind=EntryKind.EXPIRY).days == D("0")
        assert ledger.balance(w, p).days == D("1")  # 5 − 2 − 3 + 1
    assert expire_due(org, d(2027, 4, 2)) == {"expired": 0, "used": 0, "existing": 0}


def test_dispatch_starts_one_job_per_organisation_and_year(
    org: Organisation, sent: list[dict[str, Any]]
) -> None:
    w = employee(org, hire_date=d(2020, 1, 6))
    p = policy(org, carry_over_cap_days=D("5"))
    accrue(org, w, p, "8")
    sent.clear()  # the hire's onboarding-checklist job (M-04-T03) is not part of this test
    assert dispatch(NOW)["started"] == 1
    assert dispatch(NOW)["duplicate"] == 1  # the next tick: same key, nothing sent
    assert len(sent) == 1
    job = JobRun.platform_runs.get(task_name="numo9.leave.carry_over")
    assert job.idempotency_key == f"numo9.leave.carry_over:{org.public_id}:2026"
    result = deliver(carry_over_job, sent[0])
    assert result == {"status": "closed", "year": 2026, "capped": 1}
    assert deliver(carry_over_job, sent[0]) == result  # redelivered: stored result
    job.refresh_from_db()
    assert job.status == JobStatus.SUCCEEDED
    with org_context(org):
        assert LeaveEntry.objects.filter(kind=EntryKind.CARRY_OVER).count() == 1
    # closed from now on: never started again, even after the job run is purged
    JobRun.platform_runs.all().delete()
    assert dispatch(NOW) == {"started": 0, "duplicate": 0, "closed": 1, "expiries": 0}


def test_each_organisation_on_its_own_date(org: Organisation, sent: list[dict[str, Any]]) -> None:
    policy(org)
    early = dt.datetime(2027, 1, 1, 3, 0, tzinfo=dt.UTC)  # still 31 Dec 2026 in Toronto
    dispatch(early)
    assert sent[-1]["kwargs"]["year"] == 2025
    dispatch(NOW)
    assert sent[-1]["kwargs"]["year"] == 2026
    Organisation.objects.create(name="No leave Co.")  # no policy: never dispatched
    assert dispatch(NOW)["duplicate"] == 1


def test_dispatch_starts_the_expiry_job(org: Organisation, sent: list[dict[str, Any]]) -> None:
    w = employee(org, hire_date=d(2020, 1, 6))
    p = policy(org, carry_over_cap_days=D("5"), carry_over_expiry_months=3)
    accrue(org, w, p, "4")
    close_year(org, 2026)
    april = dt.datetime(2027, 4, 1, 15, 0, tzinfo=dt.UTC)
    assert dispatch(april)["expiries"] == 1
    message = next(m for m in sent if m["task"] == "numo9.leave.expire_carried")
    assert deliver(expire_carried_job, message) == {"expired": 1, "used": 0, "existing": 0}
    assert dispatch(april)["expiries"] == 0  # nothing left to lapse


def test_expiry_dates_and_the_beat_schedule() -> None:
    assert expiry_date(2026, 3) == d(2027, 3, 31)
    assert expiry_date(2026, 12) == d(2027, 12, 31)
    assert expiry_date(2026, 14) == d(2028, 2, 29)
    entry = settings.CELERY_BEAT_SCHEDULE["numo9.leave.year_end"]
    assert entry["task"] == "numo9.leave.year_end"
