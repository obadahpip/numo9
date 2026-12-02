"""J-03-T06 — billed entries follow their invoice: removing a billed line releases its entries
(draft editor and revision, D-03b), kept lines are re-linked to the new line and revision,
deleting the draft and voiding the invoice release everything, approving links revision 0, and a
credit note that credits the invoice in full releases its entries (a partial one doesn't)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.sales.credit_notes import approve as approve_note
from numo9.sales.credit_notes import credit_invoice
from numo9.sales.posting import approve, void
from numo9.sales.revise import revise
from numo9.sales.revisions import build_revision
from numo9.tenancy.context import org_context
from numo9.timesheets.billing import billable_items, pull
from numo9.timesheets.models import (
    BillableLink,
    BillableLinkStatus,
    ReleaseReason,
    TimeEntryStatus,
)
from tests.billable_helpers import approved_time, billing_books, draft_invoice

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    """Two approved entries pulled one line each into a draft (typed line + 2 billed lines)."""
    books = billing_books()
    books["t1"] = approved_time(books["alex"], books["reno"], 120, task=books["demolition"])
    books["t2"] = approved_time(books["jo"], books["reno"], 60, task=books["cabinets"])
    books["invoice"] = draft_invoice(books)
    pull(books["invoice"], [f"time:{books['t1'].public_id}", f"time:{books['t2'].public_id}"])
    return books


def status_of(books: dict[str, Any], name: str) -> str:
    with org_context(books["org"]):
        books[name].refresh_from_db()
        return str(books[name].status)


def links(books: dict[str, Any], **filters: Any) -> list[BillableLink]:
    with org_context(books["org"]):
        return list(BillableLink.objects.filter(invoice=books["invoice"], **filters).order_by("pk"))


def api(books: dict[str, Any]) -> Client:
    client = Client()
    client.force_login(books["owner"])
    return client


def editor_body(books: dict[str, Any], keep: list[int]) -> dict[str, Any]:
    """The editor's PATCH: the invoice's lines at ``keep`` positions, as the grid sends them."""
    detail = (
        api(books)
        .get(f"/api/v1/o/{books['org'].public_id}/invoices/{books['invoice'].public_id}")
        .json()
    )
    lines = [
        {
            "description": line["description"],
            "quantity": line["quantity"],
            "unit_price": line["unit_price"],
            "account": line["account"]["id"],
            "tax_code": line["tax_code"]["id"] if line["tax_code"] else None,
            **({"billable_key": line["billable_key"]} if line["billable_key"] else {}),
            **({"project": line["project"]["id"]} if line["project"] else {}),
        }
        for index, line in enumerate(detail["lines"])
        if index in keep
    ]
    return {
        "customer": detail["customer"]["id"],
        "date": detail["date"],
        "lines": lines,
        "version": detail["version"],
    }


def test_the_editor_keeps_billed_lines_and_releases_a_removed_one(books: dict[str, Any]) -> None:
    before = {link.time_entry_id: link.invoice_line_id for link in links(books)}
    url = f"/api/v1/o/{books['org'].public_id}/invoices/{books['invoice'].public_id}"
    # Keep the typed line and the first billed line (t1); drop t2's line.
    saved = api(books).patch(url, editor_body(books, [0, 1]), content_type="application/json")
    assert saved.status_code == 200, saved.json()
    assert [bool(line["billable_key"]) for line in saved.json()["lines"]] == [False, True]
    kept, removed = links(books)
    assert kept.status == BillableLinkStatus.ACTIVE
    assert kept.invoice_line_id != before[kept.time_entry_id]  # re-linked to the new line
    assert kept.invoice_line is not None
    assert str(kept.invoice_line.public_id) == saved.json()["lines"][1]["id"]
    assert (removed.status, removed.release_reason) == (
        BillableLinkStatus.RELEASED,
        ReleaseReason.LINE_REMOVED,
    )
    assert removed.released_at is not None
    assert status_of(books, "t1") == TimeEntryStatus.BILLED
    assert status_of(books, "t2") == TimeEntryStatus.APPROVED  # back to Approved
    # the released entry is offered again; the billed one isn't
    assert [i.key for i in billable_items(draft_invoice(books))] == [
        f"time:{books['t2'].public_id}"
    ]


def test_deleting_the_draft_releases_its_entries(books: dict[str, Any]) -> None:
    url = f"/api/v1/o/{books['org'].public_id}/invoices/{books['invoice'].public_id}"
    assert api(books).delete(url).status_code == 204
    assert {link.release_reason for link in links(books)} == {ReleaseReason.INVOICE_DELETED}
    assert status_of(books, "t1") == status_of(books, "t2") == TimeEntryStatus.APPROVED


def test_approval_links_revision_zero_and_a_revision_relinks_or_releases(
    books: dict[str, Any],
) -> None:
    invoice = approve(books["invoice"], books["owner"])
    zero = invoice.current_revision
    assert zero is not None
    assert {link.revision_id for link in links(books)} == {zero.pk}
    # Revision 1 keeps every line (the hours of the typed line change): re-linked to revision 1.
    with org_context(books["org"]):
        invoice.refresh_from_db()
        opened = build_revision(invoice)
    assert [bool(line.get("billable_key")) for line in opened.lines] == [False, True, True]
    opened.lines[0]["quantity"] = D("2")
    opened.reason = "Two site visits"
    first = revise(invoice, opened, books["owner"])
    with org_context(books["org"]):
        lines = {line.billable_key: line.pk for line in invoice.lines.all() if line.billable_key}
    active = links(books, status=BillableLinkStatus.ACTIVE)
    assert {link.revision_id for link in active} == {first.pk}
    assert {link.invoice_line_id for link in active} == set(lines.values())
    # Revision 2 removes t1's line: its entry is released back to Approved.
    with org_context(books["org"]):
        invoice.refresh_from_db()
        opened = build_revision(invoice)
    opened.lines.pop(1)
    opened.reason = "Demolition billed separately"
    second = revise(invoice, opened, books["owner"])
    active = links(books, status=BillableLinkStatus.ACTIVE)
    assert [link.time_entry_id for link in active] == [books["t2"].pk]
    assert active[0].revision_id == second.pk
    assert status_of(books, "t1") == TimeEntryStatus.APPROVED
    assert status_of(books, "t2") == TimeEntryStatus.BILLED


def test_voiding_releases_everything(books: dict[str, Any]) -> None:
    invoice = approve(books["invoice"], books["owner"])
    void(invoice, books["owner"], reason="Wrong customer")
    assert {link.release_reason for link in links(books)} == {ReleaseReason.INVOICE_VOIDED}
    assert status_of(books, "t1") == status_of(books, "t2") == TimeEntryStatus.APPROVED
    assert len(billable_items(draft_invoice(books))) == 2


def test_a_full_credit_note_releases_a_partial_one_does_not(books: dict[str, Any]) -> None:
    invoice = approve(books["invoice"], books["owner"])
    partial = credit_invoice(invoice, books["owner"])
    with org_context(books["org"]):
        partial.lines.exclude(position=0).delete()  # credit only the typed line
    from numo9.sales.credit_notes import recalculate

    approve_note(recalculate(partial), books["owner"])
    assert links(books, status=BillableLinkStatus.ACTIVE) != []
    assert status_of(books, "t1") == TimeEntryStatus.BILLED
    rest = credit_invoice(invoice, books["owner"])
    with org_context(books["org"]):
        rest.lines.filter(
            position=0
        ).delete()  # the billed lines: the invoice is now credited in full
    approve_note(recalculate(rest), books["owner"])
    released = links(books)
    assert {link.release_reason for link in released} == {ReleaseReason.CREDITED}
    assert {link.credit_note_id for link in released} == {rest.pk}
    assert status_of(books, "t1") == status_of(books, "t2") == TimeEntryStatus.APPROVED
