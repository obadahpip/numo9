"""FN-03-T05 — the daily loan-posting job: due payments of auto-post loans post themselves.

Acceptance: an auto-post loan's payments dated on or before the organisation's date post (source:
daily job), once — a second run posts nothing; loans posting on bank match or by confirmation are
left alone; a held payment is retried and posts once the lock moves; the hourly beat job runs
each organisation on its own local date; two workers (threads, each its own connection) running
the job at once post exactly one journal per schedule line.
"""

from __future__ import annotations

import datetime as dt
import threading
from decimal import Decimal

import pytest
from django.conf import settings as django_settings
from django.db import connection
from freezegun import freeze_time

from numo9.finance.jobs import JOB, post_due, post_due_all
from numo9.finance.models import Loan, LoanPosting, PostingMode, PostingSource, PostingStatus
from numo9.orgsettings.models import LockDate
from numo9.tenancy.context import org_context
from tests.finance_helpers import chart_org
from tests.loan_posting_helpers import active_car_loan, line, loan_entries, owed

D = dt.date


def auto(loan: Loan, mode: str = PostingMode.AUTO) -> Loan:
    with org_context(loan.organisation):
        Loan._base_manager.filter(pk=loan.pk).update(posting_mode=mode)
    loan.refresh_from_db()
    return loan


@pytest.mark.django_db
def test_due_payments_of_auto_loans_post_once() -> None:
    org = chart_org()
    loan = auto(active_car_loan(org))
    assert post_due(org, D(2027, 3, 15)) == {"posted": 4, "held": 0, "failed": 0}
    entries = loan_entries(loan)
    assert [e.date for e in entries] == [
        D(2026, 12, 1),
        D(2027, 1, 1),
        D(2027, 2, 1),
        D(2027, 3, 1),
    ]
    assert owed(loan) == line(loan, 4).closing == Decimal("33026.83")
    with org_context(org):
        assert set(LoanPosting.objects.filter(loan=loan).values_list("source", flat=True)) == {
            PostingSource.SCHEDULER
        }
    assert post_due(org, D(2027, 3, 15)) == {"posted": 0, "held": 0, "failed": 0}
    assert post_due(org, D(2027, 4, 1))["posted"] == 1
    assert len(loan_entries(loan)) == 5


@pytest.mark.django_db
def test_bank_match_and_manual_loans_are_left_alone() -> None:
    org = chart_org()
    matched = active_car_loan(org)
    assert matched.posting_mode == PostingMode.BANK_MATCH  # the default
    manual = auto(active_car_loan(org, reference="VL-2"), PostingMode.MANUAL)
    assert post_due(org, D(2027, 6, 1))["posted"] == 0
    assert loan_entries(matched) == loan_entries(manual) == []


@pytest.mark.django_db
def test_a_held_payment_is_retried_and_posts_once_the_lock_moves() -> None:
    org = chart_org()
    loan = auto(active_car_loan(org))
    with org_context(org):
        gl = LockDate(organisation=org, module="gl", level="everyone", date=D(2026, 12, 31))
        gl.save()
    # 1 Dec 2026 is locked, 1 Jan 2027 isn't
    assert post_due(org, D(2027, 1, 10)) == {"posted": 1, "held": 1, "failed": 0}
    assert post_due(org, D(2027, 1, 10)) == {"posted": 0, "held": 1, "failed": 0}  # still held
    with org_context(org):
        LockDate.objects.filter(pk=gl.pk).update(date=D(2026, 11, 30))
        auto(loan, PostingMode.BANK_MATCH)  # held payments are retried whatever the mode
    assert post_due(org, D(2027, 1, 10)) == {"posted": 1, "held": 0, "failed": 0}
    with org_context(org):
        assert set(LoanPosting.objects.values_list("status", flat=True)) == {PostingStatus.POSTED}
    assert [e.date for e in loan_entries(loan)] == [D(2026, 12, 1), D(2027, 1, 1)]


@pytest.mark.django_db
def test_the_hourly_job_uses_each_organisations_date() -> None:
    assert django_settings.CELERY_BEAT_SCHEDULE[JOB]["task"] == JOB
    org = chart_org()
    assert org.time_zone == "America/Toronto"
    loan = auto(active_car_loan(org))
    with freeze_time("2026-12-01 04:00:00"):  # 23:00 on 30 November in Toronto: not yet
        assert post_due_all()["posted"] == 0
    with freeze_time("2026-12-01 06:00:00"):  # 01:00 on 1 December
        assert post_due_all()["posted"] == 1
    with freeze_time("2026-12-01 07:00:00"):
        assert post_due_all()["posted"] == 0
    assert len(loan_entries(loan)) == 1


@pytest.mark.django_db(transaction=True)
def test_two_workers_post_one_journal_per_line() -> None:
    org = chart_org("Race Ltd.")
    loan = auto(active_car_loan(org))
    barrier = threading.Barrier(2)
    errors: list[BaseException] = []
    results: list[dict[str, int]] = []

    def worker() -> None:
        try:
            barrier.wait(timeout=10)
            results.append(post_due(org, D(2027, 6, 1)))
        except BaseException as error:  # noqa: BLE001 — reported below
            errors.append(error)
        finally:
            connection.close()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=120)
    assert errors == []
    assert sum(r["posted"] for r in results) == 7
    entries = loan_entries(loan)
    assert len(entries) == 7 and len({e.date for e in entries}) == 7
    with org_context(org):
        assert LoanPosting.objects.filter(loan=loan, status=PostingStatus.POSTED).count() == 7
    assert owed(loan) == line(loan, 7).closing
