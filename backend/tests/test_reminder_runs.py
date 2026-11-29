"""D-07-T04 — the reminder run (time travel with freezegun): a before-due reminder goes out on its
day, inside the sending window, exactly once; nothing on weekends or outside the window; a late
schedule doesn't send stale steps; one customer gets at most the daily cap; ineligible invoices and
customers without an address are logged as skipped with the reason."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from django.conf import settings
from django.db import IntegrityError, transaction
from freezegun import freeze_time

from numo9.banking.services import create_bank_account
from numo9.contacts.models import ContactPerson
from numo9.notifications.models import EmailMessage
from numo9.sales.disputes import set_disputed
from numo9.sales.models import ReminderLog, ReminderSchedule
from numo9.sales.receipts import receive_payment
from numo9.sales.reminder_runs import JOB, run_all, run_reminders
from numo9.sales.reminder_templates import ensure_default_schedule
from numo9.sales.tasks import invoice_reminders
from numo9.tenancy.context import org_context
from tests.reminder_helpers import invoice, reminder_books

pytestmark = pytest.mark.django_db
D = Decimal
TORONTO = ZoneInfo("America/Toronto")
DUE = dt.date(2026, 7, 15)  # a Wednesday: −7 is Wednesday 8 July


def at(day: dt.date, hour: int = 10, minute: int = 14) -> dt.datetime:
    return dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=TORONTO)


@pytest.fixture
def books() -> dict[str, Any]:
    books = reminder_books()
    books["org"].time_zone = "America/Toronto"
    books["org"].save()
    ensure_default_schedule(books["org"])
    return books


def logs(books: dict[str, Any], **filters: Any) -> list[ReminderLog]:
    with org_context(books["org"]):
        return list(ReminderLog.objects.filter(**filters).order_by("pk"))


def queued(books: dict[str, Any]) -> list[EmailMessage]:
    with org_context(books["org"]):
        return list(EmailMessage.objects.filter(kind="sales.invoice_reminder").order_by("pk"))


def run(books: dict[str, Any], when: dt.datetime) -> dict[str, int]:
    with freeze_time(when):
        return dict(run_reminders(books["org"]).counts)


def test_before_due_reminder_sent_on_schedule_exactly_once(books: dict[str, Any]) -> None:
    inv = invoice(books, "100.00", due=DUE)
    assert run(books, at(dt.date(2026, 7, 7))) == {}  # −8 days: no step
    assert run(books, at(dt.date(2026, 7, 8), 8, 14)) == {"outside_window": 1}  # before 9:00
    assert run(books, at(dt.date(2026, 7, 8))) == {"sent": 1}
    (log,) = logs(books)
    assert (log.invoice_id, log.offset_days, log.status, log.channel) == (
        inv.pk,
        -7,
        "sent",
        "email",
    )
    assert log.scheduled_for == dt.date(2026, 7, 8) and log.amount_due == D("113.00")
    assert log.recipients == ["ap@oncustomer.ca"] and len(log.message_ids) == 1
    (email,) = queued(books)
    assert email.to_email == "ap@oncustomer.ca"
    assert inv.number in email.subject
    # The same hour again, later that day, the next days: never a second −7 reminder.
    for when in (at(dt.date(2026, 7, 8)), at(dt.date(2026, 7, 8), 16, 14), at(dt.date(2026, 7, 9))):
        assert run(books, when) == {}
    assert len(logs(books)) == 1 and len(queued(books)) == 1
    # The due-date step on its day.
    assert run(books, at(DUE)) == {"sent": 1}
    assert [x.offset_days for x in logs(books)] == [-7, 0]


def test_no_reminders_on_weekends_or_holidays(books: dict[str, Any]) -> None:
    invoice(books, "100.00", due=dt.date(2026, 7, 18))  # −7 is Saturday 11 July
    assert run(books, at(dt.date(2026, 7, 11))) == {"outside_window": 1}
    assert run(books, at(dt.date(2026, 7, 12))) == {"outside_window": 1}
    # Monday: the step's day has passed, it is still the latest due — sent two days late.
    assert run(books, at(dt.date(2026, 7, 13))) == {"sent": 1}
    assert run(books, at(dt.date(2026, 7, 1))) == {"outside_window": 1}  # Canada Day


def test_a_late_schedule_sends_only_the_latest_step(books: dict[str, Any]) -> None:
    invoice(books, "100.00", due=dt.date(2026, 6, 26))
    # 8 July: −7, 0 and +7 (3 July) are unlogged; +7 is the latest due → sent, the rest superseded.
    assert run(books, at(dt.date(2026, 7, 8))) == {"sent": 1, "skipped": 2}
    rows = {x.offset_days: (x.status, x.reason) for x in logs(books)}
    assert rows == {-7: ("skipped", "superseded"), 0: ("skipped", "superseded"), 7: ("sent", "")}
    old = invoice(books, "50.00", date=dt.date(2026, 4, 1), due=dt.date(2026, 5, 4))
    # Its +30 step was 3 June: more than a week ago — logged missed, never sent this late.
    assert run(books, at(dt.date(2026, 7, 9))) == {"skipped": 5}
    assert {x.reason for x in logs(books, invoice=old)} == {"superseded", "missed"}


def test_daily_cap_per_customer(books: dict[str, Any]) -> None:
    first = invoice(books, "100.00", due=DUE)
    second = invoice(books, "200.00", due=DUE)
    assert run(books, at(dt.date(2026, 7, 8))) == {"sent": 1, "deferred": 1}
    assert [x.invoice_id for x in logs(books)] == [first.pk]
    assert run(books, at(dt.date(2026, 7, 8), 15, 14)) == {"deferred": 1}  # same local day
    assert run(books, at(dt.date(2026, 7, 9))) == {"sent": 1}
    assert [x.invoice_id for x in logs(books)] == [first.pk, second.pk]


def test_ineligible_and_unreachable_are_logged_skipped(books: dict[str, Any]) -> None:
    disputed = invoice(books, "100.00", due=DUE)
    set_disputed(disputed, True, books["owner"], reason="Wrong colour")
    bc = invoice(books, "100.00", due=DUE, province="BC")  # nobody to email at the BC customer
    with org_context(books["org"]):
        ContactPerson.objects.filter(contact=bc.contact).update(include_in_emails=False)
    assert run(books, at(dt.date(2026, 7, 8))) == {"skipped": 2}
    rows = {x.invoice_id: x.reason for x in logs(books)}
    assert rows == {disputed.pk: "disputed", bc.pk: "no_email"}
    assert queued(books) == []


def test_partial_payment_reminds_the_remaining_balance(books: dict[str, Any]) -> None:
    inv = invoice(books, "100.00", due=DUE)
    bank = create_bank_account(books["org"], type="chequing", display_name="TD")
    receive_payment(
        inv.contact, bank, dt.date(2026, 7, 2), D("13.00"), allocations=[(inv, D("13.00"))]
    )
    run(books, at(dt.date(2026, 7, 8)))
    (log,) = logs(books)
    assert log.amount_due == D("100.00")
    (email,) = queued(books)
    assert "$100.00" in email.text_body


def test_one_log_row_per_invoice_and_step(books: dict[str, Any]) -> None:
    run(books, at(dt.date(2026, 7, 8)))
    invoice(books, "100.00", due=DUE)
    run(books, at(dt.date(2026, 7, 8)))
    (log,) = logs(books)
    with org_context(books["org"]), pytest.raises(IntegrityError), transaction.atomic():
        log.pk = None
        log.public_id = uuid.uuid4()
        log.save()


def test_run_all_and_beat(books: dict[str, Any]) -> None:
    invoice(books, "100.00", due=DUE)
    with freeze_time(at(dt.date(2026, 7, 8))):
        assert run_all()["sent"] == 1
        assert invoice_reminders.run() == {}  # the job: nothing left to send
    assert settings.CELERY_BEAT_SCHEDULE[JOB]["task"] == JOB == invoice_reminders.name


def test_inactive_schedule_sends_nothing(books: dict[str, Any]) -> None:
    invoice(books, "100.00", due=DUE)
    with org_context(books["org"]):
        ReminderSchedule.objects.update(is_active=False)
    assert run(books, at(dt.date(2026, 7, 8))) == {}
