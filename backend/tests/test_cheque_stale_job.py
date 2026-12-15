"""E-06-T09 — the stale-dated cheque job: an Issued or Printed cheque not cleared more than the
organisation's days (``OrganisationSettings.cheque_stale_days``, default 180) after its date
becomes Stale-dated; cleared and void cheques are left alone; the days are configurable; the job
is scheduled daily and is safe to repeat; the register's ``stale`` flag follows the setting."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError

from numo9.audit.models import AuditEvent
from numo9.orgsettings.service import get_settings
from numo9.purchases import cheques
from numo9.purchases.models import Cheque, ChequeStatus
from numo9.purchases.payments_api import cheque_row
from numo9.purchases.tasks import STALE_CHEQUES, stale_cheques
from numo9.tenancy.context import org_context
from tests.job_helpers import deliver
from tests.payment_helpers import payment_books

pytestmark = pytest.mark.django_db
S = ChequeStatus
TODAY = dt.date(2026, 12, 14)


@pytest.fixture
def books() -> dict[str, Any]:
    return payment_books()


def issue(books: dict[str, Any], date: dt.date, amount: str = "100.00") -> Cheque:
    return cheques.issue(
        books["bank"], books["supplier"], Decimal(amount), date, user=books["owner"]
    )


def days_ago(n: int) -> dt.date:
    return TODAY - dt.timedelta(days=n)


def test_uncleared_cheque_older_than_180_days_becomes_stale(books: dict[str, Any]) -> None:
    old = issue(books, days_ago(181))
    printed = cheques.change_status(issue(books, days_ago(200)), S.PRINTED, books["owner"])
    on_the_day = issue(books, days_ago(180))  # exactly 180 days: not yet
    recent = issue(books, days_ago(10))
    cleared = cheques.change_status(
        cheques.change_status(issue(books, days_ago(300)), S.PRINTED), S.CLEARED
    )
    void = cheques.change_status(issue(books, days_ago(300)), S.VOID, reason="Spoiled")

    marked = cheques.mark_stale(books["org"], TODAY)

    assert {c.pk for c in marked} == {old.pk, printed.pk}
    status = dict(Cheque._base_manager.values_list("pk", "status"))
    assert status[old.pk] == status[printed.pk] == S.STALE
    assert status[on_the_day.pk] == status[recent.pk] == S.ISSUED
    assert status[cleared.pk] == S.CLEARED
    assert status[void.pk] == S.VOID
    old.refresh_from_db()
    assert old.stale_at is not None
    with org_context(books["org"]):
        events = AuditEvent.objects.filter(action="purchases.cheque.stale")
        assert events.count() == 2
        assert {e.actor_kind for e in events} == {"system"}  # the job, not a person


def test_days_are_configurable(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        settings = get_settings(books["org"])
        assert settings.cheque_stale_days == 180
        settings.cheque_stale_days = 90
        settings.full_clean()
        settings.save()
    assert cheques.stale_days(books["org"]) == 90
    ninety_one = issue(books, days_ago(91))
    ninety = issue(books, days_ago(90))
    assert [c.pk for c in cheques.mark_stale(books["org"], TODAY)] == [ninety_one.pk]
    ninety.refresh_from_db()
    assert ninety.status == S.ISSUED
    # The register's flag follows the setting too.
    assert cheque_row(ninety, TODAY)["stale"] is False
    assert cheque_row(issue(books, days_ago(95)), TODAY)["stale"] is True


def test_days_must_be_at_least_one(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        settings = get_settings(books["org"])
        settings.cheque_stale_days = 0
        with pytest.raises(ValidationError) as refused:
            settings.full_clean()
    assert "cheque_stale_days" in refused.value.error_dict


def test_job_is_scheduled_daily_and_is_safe_to_repeat(
    books: dict[str, Any], sent: list[dict[str, Any]]
) -> None:
    from numo9.celery import app as celery_app
    from numo9.jobs.runtime import start_job

    entry = celery_app.conf.beat_schedule[STALE_CHEQUES]
    assert entry["task"] == STALE_CHEQUES
    a = issue(books, dt.date(2025, 1, 5))
    b = issue(books, dt.date(2025, 2, 5))
    keep = issue(books, dt.date.today())

    start_job(stale_cheques, key="today")
    assert deliver(stale_cheques, sent[0]) == {"organisations": 1, "stale": 2}
    statuses = dict(Cheque._base_manager.values_list("pk", "status"))
    assert statuses[a.pk] == statuses[b.pk] == S.STALE
    assert statuses[keep.pk] == S.ISSUED

    # Again: nothing left to stale-date; a stale cheque deposited late can still clear.
    assert cheques.mark_stale_all() == {"organisations": 1, "stale": 0}
    assert cheques.change_status(a, S.CLEARED).status == S.CLEARED
