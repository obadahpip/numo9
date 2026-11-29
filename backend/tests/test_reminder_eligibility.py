"""D-07-T03 — the reminder eligibility engine: no reminder for paid, void, disputed, opted-out,
paused, below-minimum or credit-covered invoices; a partly paid invoice is reminded for what is
left at its current revision."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest

from numo9.banking.services import create_bank_account
from numo9.contacts.models import Contact
from numo9.sales.disputes import set_disputed
from numo9.sales.models import Invoice, ReminderStep
from numo9.sales.posting import void
from numo9.sales.receipts import receive_payment
from numo9.sales.reminder_templates import ensure_default_schedule
from numo9.sales.reminders import ReminderRefused, eligibility, set_reminders_paused
from numo9.tenancy.context import org_context
from tests.credit_note_helpers import posted_credit_note
from tests.reminder_helpers import invoice, reminder_books
from tests.sales_helpers import draft

pytestmark = pytest.mark.django_db
D = Decimal
TODAY = dt.date(2026, 7, 8)


@pytest.fixture
def books() -> dict[str, Any]:
    books = reminder_books()
    books["bank"] = create_bank_account(books["org"], type="chequing", display_name="TD")
    books["invoice"] = invoice(books, "100.00")  # 113.00 with HST, due 1 July
    return books


def step(books: dict[str, Any], min_amount: str = "1.00") -> ReminderStep:
    schedule = ensure_default_schedule(books["org"])
    with org_context(books["org"]):
        found: ReminderStep = schedule.steps.get(offset_days=7)
        found.min_amount = D(min_amount)
        return found


def fresh(books: dict[str, Any]) -> Invoice:
    with org_context(books["org"]):
        found: Invoice = Invoice.objects.select_related("contact").get(pk=books["invoice"].pk)
        return found


def pay(books: dict[str, Any], amount: str) -> None:
    receive_payment(
        books["customers"]["ON"],
        books["bank"],
        dt.date(2026, 7, 2),
        D(amount),
        allocations=[(books["invoice"], D(amount))],
    )


def nothing(books: dict[str, Any]) -> None:
    return None


def paid(books: dict[str, Any]) -> None:
    pay(books, "113.00")


def voided(books: dict[str, Any]) -> None:
    void(books["invoice"], books["owner"], reason="Entered twice")


def disputed(books: dict[str, Any]) -> None:
    set_disputed(books["invoice"], True, books["owner"], reason="Wrong quantity")


def opted_out(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        Contact.objects.filter(pk=books["invoice"].contact_id).update(reminders_opt_out=True)


def paused(books: dict[str, Any]) -> None:
    set_reminders_paused(books["invoice"], True, books["owner"])


def below_minimum(books: dict[str, Any]) -> None:
    pay(books, "100.00")  # 13.00 left; the step asks for 50.00


def prepaid(books: dict[str, Any]) -> None:
    receive_payment(
        books["customers"]["ON"], books["bank"], dt.date(2026, 7, 3), D("200.00"), allocations=[]
    )


def credit_noted(books: dict[str, Any]) -> None:
    posted_credit_note(books, "100.00", books["owner"], date=dt.date(2026, 7, 3))  # 113.00


def partly_prepaid(books: dict[str, Any]) -> None:
    receive_payment(
        books["customers"]["ON"], books["bank"], dt.date(2026, 7, 3), D("20.00"), allocations=[]
    )


@pytest.mark.parametrize(
    ("change", "min_amount", "reason", "amount_due"),
    [
        (nothing, "1.00", "", "113.00"),
        (paid, "1.00", "paid", "0.00"),
        (voided, "1.00", "void", "0.00"),
        (disputed, "1.00", "disputed", "113.00"),
        (opted_out, "1.00", "opted_out", "113.00"),
        (paused, "1.00", "paused", "113.00"),
        (below_minimum, "50.00", "below_minimum", "13.00"),
        (below_minimum, "1.00", "", "13.00"),  # partial payment: the remaining balance
        (prepaid, "1.00", "credit_covered", "113.00"),
        (credit_noted, "1.00", "credit_covered", "113.00"),
        (partly_prepaid, "1.00", "", "113.00"),  # 20.00 of credit doesn't cover 113.00
    ],
    ids=[
        "open",
        "paid",
        "void",
        "disputed",
        "opted_out",
        "paused",
        "below_minimum",
        "partial_payment",
        "prepayment_covers",
        "credit_note_covers",
        "credit_too_small",
    ],
)
def test_eligibility(
    books: dict[str, Any],
    change: Callable[[dict[str, Any]], None],
    min_amount: str,
    reason: str,
    amount_due: str,
) -> None:
    the_step = step(books, min_amount)
    change(books)
    result = eligibility(fresh(books), the_step, as_at=TODAY)
    assert (result.reason, result.eligible) == (reason, reason == "")
    assert result.amount_due == D(amount_due)


def test_a_draft_is_not_reminded(books: dict[str, Any]) -> None:
    made = draft(books, [("1", "50.00", "sales.ON.standard")])
    assert eligibility(made, as_at=TODAY).reason == "not_posted"


def test_no_due_date(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        Invoice.objects.filter(pk=books["invoice"].pk).update(due_date=None)
    assert eligibility(fresh(books), as_at=TODAY).reason == "no_due_date"


def test_pause_resumes_and_is_audited(books: dict[str, Any]) -> None:
    from numo9.audit.models import AuditEvent

    paused(books)
    assert fresh(books).reminders_paused is True
    with org_context(books["org"]):
        event = AuditEvent.objects.filter(changes__has_key="reminders_paused").latest("pk")
    assert event.changes["reminders_paused"] == [False, True]
    set_reminders_paused(books["invoice"], False, books["owner"])
    assert eligibility(fresh(books), as_at=TODAY).eligible


def test_a_draft_cannot_be_paused(books: dict[str, Any]) -> None:
    made = draft(books, [("1", "50.00", "sales.ON.standard")])
    with pytest.raises(ReminderRefused) as refused:
        set_reminders_paused(made, True, books["owner"])
    assert refused.value.code == "sales.reminder.not_posted"
