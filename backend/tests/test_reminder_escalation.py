"""D-07-T05 — escalation: a step can notify the owner or the salesperson and put the customer on
credit hold; a customer on hold can't get a new invoice in block mode without an approved override
(warn mode posts with a warning); releasing the hold lets invoices through again."""

from __future__ import annotations

import datetime as dt
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from freezegun import freeze_time

from numo9.accounts.models import User
from numo9.contacts.credit import (
    CreditLimitBlocked,
    approve_override,
    request_override,
    set_credit_hold,
)
from numo9.contacts.models import Contact
from numo9.notifications.models import Notification
from numo9.sales.disputes import set_disputed
from numo9.sales.models import Invoice, ReminderLog, ReminderStep
from numo9.sales.posting import approve
from numo9.sales.reminder_runs import run_reminders
from numo9.sales.reminder_templates import FINAL, ensure_default_schedule
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.reminder_helpers import invoice, reminder_books
from tests.sales_helpers import draft

pytestmark = pytest.mark.django_db
TORONTO = ZoneInfo("America/Toronto")
DUE = dt.date(2026, 6, 8)  # +30 is Wednesday 8 July
STEP_DAY = dt.datetime(2026, 7, 8, 10, 14, tzinfo=TORONTO)


@pytest.fixture
def books() -> dict[str, Any]:
    books = reminder_books()
    books["org"].time_zone = "America/Toronto"
    books["org"].save()
    clerk = User.objects.create_user("clerk@maple.ca", name="Clerk")
    OrganisationMember.objects.create(organisation=books["org"], user=clerk, role="admin")
    books["clerk"] = clerk
    schedule = ensure_default_schedule(books["org"])
    with org_context(books["org"]):
        ReminderStep.objects.filter(schedule=schedule).exclude(offset_days=30).update(
            is_active=False
        )
        ReminderStep.objects.filter(schedule=schedule, offset_days=30).update(
            template=FINAL,
            escalation=["notify_owner", "notify_salesperson", "credit_hold"],
        )
    return books


def customer(books: dict[str, Any]) -> Contact:
    with org_context(books["org"]):
        found: Contact = Contact.objects.get(pk=books["customers"]["ON"].pk)
        return found


def overdue(books: dict[str, Any], **kw: Any) -> Invoice:
    made: Invoice = invoice(books, "100.00", date=dt.date(2026, 5, 9), due=DUE)
    if kw.get("created_by"):
        with org_context(books["org"]):
            Invoice.objects.filter(pk=made.pk).update(created_by=kw["created_by"])
    return made


def run(books: dict[str, Any]) -> dict[str, int]:
    with freeze_time(STEP_DAY):
        return dict(run_reminders(books["org"]).counts)


def notified(books: dict[str, Any], user: Any) -> list[Notification]:
    with org_context(books["org"]):
        return list(
            Notification.objects.filter(recipient=user, title_key__contains="reminder.escalated")
        )


def test_step_notifies_and_puts_the_customer_on_credit_hold(books: dict[str, Any]) -> None:
    inv = overdue(books, created_by=books["clerk"])
    assert run(books) == {"sent": 1}
    with org_context(books["org"]):
        log = ReminderLog.objects.get()
    assert log.escalations == ["credit_hold", "notify_owner", "notify_salesperson"]
    held = customer(books)
    assert held.credit_hold and held.credit_hold_since is not None
    assert inv.number in held.credit_hold_reason
    (owner_note,) = notified(books, books["owner"])
    assert owner_note.link.endswith(f"/sales/invoices/{inv.public_id}")
    assert owner_note.body_params["number"] == inv.number
    assert len(notified(books, books["clerk"])) == 1  # the salesperson: who raised it


def test_credit_hold_blocks_new_invoices_in_block_mode(books: dict[str, Any]) -> None:
    overdue(books)
    with org_context(books["org"]):
        Contact.objects.filter(pk=books["customers"]["ON"].pk).update(credit_mode="block")
    run(books)
    new = draft(books, [("1", "10.00", "sales.ON.standard")])
    with pytest.raises(CreditLimitBlocked) as blocked:
        approve(new, books["clerk"])
    assert blocked.value.get_codes() == "contact.credit_hold_blocked"
    assert (blocked.value.extra or {})["on_hold"] is True
    with org_context(books["org"]):
        new.refresh_from_db()
        assert new.status == "draft"
        override = request_override(
            customer(books),
            new.total,
            user=books["clerk"],
            reason="Paid by cheque today",
            document_type="invoice",
            document_ref=str(new.public_id),
        )
        approve_override(override, books["owner"])
    assert approve(new, books["clerk"]).status == "approved"
    another = draft(books, [("1", "10.00", "sales.ON.standard")])
    with pytest.raises(CreditLimitBlocked):
        approve(another, books["clerk"])
    with org_context(books["org"]):
        set_credit_hold(customer(books), False, books["owner"])
    assert approve(another, books["clerk"]).status == "approved"
    released = customer(books)
    assert (released.credit_hold, released.credit_hold_since, released.credit_hold_reason) == (
        False,
        None,
        "",
    )


def test_credit_hold_warns_in_warn_mode(books: dict[str, Any]) -> None:
    overdue(books)
    run(books)
    approved = approve(draft(books, [("1", "10.00", "sales.ON.standard")]), books["clerk"])
    assert approved.status == "approved"
    assert "on credit hold" in approved.credit_warning  # type: ignore[attr-defined]


def test_no_escalation_for_a_disputed_invoice(books: dict[str, Any]) -> None:
    inv = overdue(books)
    set_disputed(inv, True, books["owner"], reason="Damaged")
    assert run(books) == {"skipped": 1}
    assert customer(books).credit_hold is False
    assert notified(books, books["owner"]) == []


def test_an_opted_out_customer_still_escalates(books: dict[str, Any]) -> None:
    overdue(books)
    with org_context(books["org"]):
        Contact.objects.filter(pk=books["customers"]["ON"].pk).update(reminders_opt_out=True)
    assert run(books) == {"skipped": 1}
    with org_context(books["org"]):
        log = ReminderLog.objects.get()
    assert log.reason == "opted_out" and "credit_hold" in log.escalations
    assert customer(books).credit_hold is True
