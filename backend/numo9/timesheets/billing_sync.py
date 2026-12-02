"""Billed entries follow their invoice (J-03-T06): release and re-link.

An invoice's lines are replaced on every save — the draft editor (``sales.invoices_api``) and a
revision of a posted invoice (D-03b, ``sales.revise``) delete and recreate them — so a billed
line is recognised by its ``billable_key`` (kept by the API and the revision snapshots):

- ``sync_invoice(invoice)`` — after the invoice's lines were saved: each active link moves to the
  line that carries its key now (and to the invoice's current revision once it is posted); a link
  whose key no longer is on any line is **released** (``line_removed``) — the line was removed
  in the editor or in a revision — and so is one whose entry belongs to another customer than the
  invoice's now;
- ``release_invoice(invoice, reason)`` — every active link of the invoice released: the draft was
  deleted (``invoice_deleted``) or the invoice voided (``invoice_voided``);
- ``credit_note_approved(note)`` — a credit note that brings the credited invoice's approved credit
  notes to its total (credited in full) releases the invoice's entries (``credited``, naming the
  note); a partial credit note is a price adjustment: the entries stay billed.

A released link is kept (status released, when and why) for the history; its time entry goes back
to **Approved** (unless another active link bills it) so the next pull offers it again. Every
function runs in the caller's transaction (the save, the revision, the void).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.utils import timezone

from .models import BillableKind, BillableLink, BillableLinkStatus, ReleaseReason, TimeEntryStatus


def _active(invoice: Any) -> Any:
    return (
        BillableLink._base_manager.select_for_update(of=("self",))
        .filter(invoice_id=invoice.pk, status=BillableLinkStatus.ACTIVE)
        .select_related("time_entry", "time_entry__project", "bill_line", "claim_line")
        .order_by("pk")
    )


def _customer_of(link: BillableLink) -> int | None:
    if link.kind == BillableKind.TIME:
        return link.time_entry.project.contact_id if link.time_entry else None
    entry = link.bill_line if link.kind == BillableKind.BILL_LINE else link.claim_line
    return entry.billable_customer_id if entry is not None else None


def release(
    links: list[BillableLink], reason: str, *, credit_note: Any = None
) -> list[BillableLink]:
    """Release ``links`` (module docstring); returns them."""
    if not links:
        return links
    from .models import TimeEntry

    now = timezone.now()
    for link in links:
        link.status = BillableLinkStatus.RELEASED
        link.released_at = now
        link.release_reason = reason
        link.credit_note = credit_note
        link.save(
            update_fields=[
                "status",
                "released_at",
                "release_reason",
                "credit_note",
                "updated_at",
            ]
        )
    entries = [link.time_entry_id for link in links if link.time_entry_id is not None]
    still_billed = set(
        BillableLink._base_manager.filter(
            time_entry_id__in=entries, status=BillableLinkStatus.ACTIVE
        ).values_list("time_entry_id", flat=True)
    )
    for entry in TimeEntry._base_manager.select_for_update().filter(
        pk__in=[pk for pk in entries if pk not in still_billed],
        status=TimeEntryStatus.BILLED,
    ):
        entry.status = TimeEntryStatus.APPROVED
        entry.save(update_fields=["status", "updated_at"])
    return links


def sync_invoice(invoice: Any) -> dict[str, int]:
    """Re-link or release the invoice's active links after its lines were saved (module
    docstring). Returns ``{"relinked": n, "released": m}``."""
    from numo9.sales.models import InvoiceLine

    links = list(_active(invoice))
    if not links:
        return {"relinked": 0, "released": 0}
    lines = {
        line.billable_key: line
        for line in InvoiceLine._base_manager.filter(
            document_id=invoice.pk, billable_key__isnull=False
        )
    }
    revision_id = getattr(invoice, "current_revision_id", None)
    gone: list[BillableLink] = []
    relinked = 0
    for link in links:
        line = lines.get(link.line_key)
        if line is None or _customer_of(link) != invoice.contact_id:
            gone.append(link)
            continue
        if link.invoice_line_id != line.pk or link.revision_id != revision_id:
            link.invoice_line = line
            link.revision_id = revision_id
            link.save(update_fields=["invoice_line", "revision", "updated_at"])
            relinked += 1
    release(gone, ReleaseReason.LINE_REMOVED)
    return {"relinked": relinked, "released": len(gone)}


def release_invoice(invoice: Any, reason: str) -> int:
    """Release every active link of the invoice; returns how many."""
    return len(release(list(_active(invoice)), reason))


def credit_note_approved(note: Any) -> int:
    """Release the credited invoice's entries when its approved credit notes reach its total
    (module docstring); returns how many links were released."""
    from django.db.models import Sum

    from numo9.sales.models import CreditNote, CreditNoteStatus

    invoice = note.invoice if note.invoice_id else None
    if invoice is None:
        return 0
    credited = CreditNote._base_manager.filter(
        invoice_id=invoice.pk, deleted_at__isnull=True
    ).exclude(
        status__in=(
            CreditNoteStatus.DRAFT,
            CreditNoteStatus.AWAITING_APPROVAL,
            CreditNoteStatus.VOID,
        )
    )
    total = credited.aggregate(total=Sum("total"))["total"] or Decimal("0")
    if Decimal(total) < Decimal(invoice.total):
        return 0
    return len(release(list(_active(invoice)), ReleaseReason.CREDITED, credit_note=note))
