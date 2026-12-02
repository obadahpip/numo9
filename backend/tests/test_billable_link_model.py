"""J-03-T02 — ``BillableLink``: an entry (time, bill line or claim line) on an invoice line; a
duplicate *active* link is impossible at the database (partial unique index per entry), a
released link lets the entry be billed again, and the link names exactly the entry of its kind."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from numo9.tenancy.context import org_context
from numo9.timesheets.models import (
    BillableKind,
    BillableLink,
    BillableLinkStatus,
    ReleaseReason,
)
from tests.billable_helpers import approved_time, billing_books, draft_invoice

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    books = billing_books()
    books["entry"] = approved_time(books["alex"], books["reno"], 90)
    books["invoice"] = draft_invoice(books)
    return books


def link(books: dict[str, Any], **fields: Any) -> BillableLink:
    values: dict[str, Any] = {
        "organisation": books["org"],
        "kind": BillableKind.TIME,
        "time_entry": books["entry"],
        "invoice": books["invoice"],
        "line_key": uuid.uuid4(),
        "quantity": Decimal("1.5"),
        "cost": Decimal("150.00"),
        "amount": Decimal("150.00"),
    }
    values.update(fields)
    with org_context(books["org"]):
        made = BillableLink(**values)
        made.save()
        return made


def test_a_link_names_its_entry_and_invoice(books: dict[str, Any]) -> None:
    made = link(books)
    with org_context(books["org"]):
        made.refresh_from_db()
        assert made.entry == books["entry"]
        assert made.is_active and made.status == BillableLinkStatus.ACTIVE
        assert list(books["entry"].billable_links.all()) == [made]
        assert list(books["invoice"].billable_links.all()) == [made]


def test_a_duplicate_active_link_is_impossible_at_the_database(books: dict[str, Any]) -> None:
    link(books)
    other = draft_invoice(books)
    with pytest.raises(IntegrityError, match="timesheets_billable_time_once"), transaction.atomic():
        link(books, invoice=other)


def test_a_released_link_lets_the_entry_be_billed_again(books: dict[str, Any]) -> None:
    first = link(books)
    with org_context(books["org"]):
        first.status = BillableLinkStatus.RELEASED
        first.released_at = timezone.now()
        first.release_reason = ReleaseReason.LINE_REMOVED
        first.save()
    again = link(books, invoice=draft_invoice(books))
    with org_context(books["org"]):
        assert BillableLink.objects.filter(time_entry=books["entry"]).count() == 2
        assert again.is_active


def test_the_link_holds_exactly_the_entry_of_its_kind(books: dict[str, Any]) -> None:
    with pytest.raises(IntegrityError, match="timesheets_billable_one_entry"), transaction.atomic():
        link(books, kind=BillableKind.BILL_LINE)


def test_a_released_link_says_when(books: dict[str, Any]) -> None:
    with (
        pytest.raises(IntegrityError, match="timesheets_billable_release_iff_released"),
        transaction.atomic(),
    ):
        link(books, status=BillableLinkStatus.RELEASED)


def test_amounts_are_never_negative(books: dict[str, Any]) -> None:
    with (
        pytest.raises(IntegrityError, match="timesheets_billable_amounts_valid"),
        transaction.atomic(),
    ):
        link(books, amount=Decimal("-1"))


def test_the_invoice_line_key(books: dict[str, Any]) -> None:
    key = uuid.uuid4()
    with org_context(books["org"]):
        line = books["invoice"].lines.get()
        line.billable_key = key
        line.save()
        line.refresh_from_db()
        assert line.billable_key == key
    made = link(books, invoice_line=line, line_key=key)
    with org_context(books["org"]):
        assert made.invoice_line == line
