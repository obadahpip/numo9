"""Stock hooks of the sales documents (H-04-T08 … T10): what invoice approval, invoice revision,
invoice void and credit-note approval call — one call each, so the sales services stay as they
were.

- ``invoice_posted(invoice, revision, user)`` (H-04-T08) — each line of a **tracked** item issues
  its base quantity from the default location: an **issue movement** at the costing service's
  cost (H-05; the fixed-cost stub until then) and one journal **Dr COGS / Cr Inventory** (the
  item's accounts, else the organisation's), dated the invoice date, its source the invoice
  **revision** (``sales.invoice_revision``) — linked to the revision whose journal sold it.
  Services and untracked goods never move stock (H-01 acceptance, H-04-T14).
- ``invoice_revised(invoice, previous, revision, user)`` (H-04-T09) — in the revision's
  transaction: the superseded revision's movements are reversed (opposite movements at the same
  costs, the reversal of its COGS journal on that journal's date: it nets to zero where it was)
  and the current revision's lines are issued — 10 → 8 leaves a net issue of 8 and COGS for 8.
- ``invoice_voided(invoice, user, date)`` — a void gives the stock back (reverses the current
  revision's movements on the void date).
- ``sales_facts(document)`` (H-09-T04) — once an invoice is approved, revised or voided, or a credit
  note approved, and saved: its rows of the analytics fact snapshot are replaced
  (``numo9.inventory.analytics_facts``), in the same transaction.
- ``credit_note_posted(note, user)`` (H-04-T10) — each credit-note line marked **return to
  stock** (``CreditNoteReturn``, with the location it goes back to) is a negative issue: stock
  in, **Dr Inventory / Cr COGS** at the cost the credited invoice issued it at (else the costing
  service's).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.ledger.models import JournalType
from numo9.ledger.services import ACTING
from numo9.orgsettings.models import LockModule

from . import sources
from .accounts import cogs_account
from .models import MovementType, StockMovement
from .movements import MovementLine, MovementService

ZERO = Decimal(0)


def _tracked_lines(document: Any) -> list[Any]:
    return [
        line
        for line in document.lines.select_related(
            "item__base_unit", "item__cogs_account", "item__inventory_account"
        ).order_by("position", "pk")
        if line.item_id is not None and line.item.is_tracked and Decimal(line.quantity) != 0
    ]


def _qty(line: Any) -> Decimal:
    return Decimal(line.base_qty if line.base_qty is not None else line.quantity)


def issue_revision(invoice: Any, revision: Any, user: Any = ACTING) -> list[StockMovement]:
    """Issue the stock of ``invoice``'s lines (its current rows) for ``revision``."""
    from .locations import default_location

    lines = _tracked_lines(invoice)
    if not lines:
        return []
    location = default_location(invoice.organisation)
    number = revision.number_display or invoice.number
    done = MovementService.record(
        [
            MovementLine(
                line.item,
                location,
                -_qty(line),
                MovementType.ISSUE,
                contra_account=cogs_account(line.item),
                source_line_id=str(line.public_id),
                contact=invoice.contact,
                description=_("Sold on invoice %(number)s") % {"number": number},
            )
            for line in lines
        ],
        date=invoice.date,
        source_type=sources.INVOICE_REVISION,
        source_id=str(revision.public_id),
        narration=_("Cost of goods sold — invoice %(number)s") % {"number": number},
        journal_type=JournalType.SALES,
        module=LockModule.AR,
        user=user,
    )
    return done.movements


def movements_of(source_type: str, source_id: str, organisation: Any) -> list[StockMovement]:
    """The live (not reversed, not reversals) movements of a source document."""
    return list(
        StockMovement._base_manager.filter(
            organisation_id=organisation.pk,
            source_type=source_type,
            source_id=str(source_id),
            reversal_of__isnull=True,
            reversed_by__isnull=True,
        )
        .select_related("item", "location", "journal_entry")
        .order_by("pk")
    )


def invoice_posted(invoice: Any, revision: Any, user: Any = ACTING) -> None:
    """Invoice approval (H-04-T08): issue movements and COGS for revision 0."""
    issue_revision(invoice, revision, user)


def invoice_revised(invoice: Any, previous: Any, revision: Any, user: Any = ACTING) -> None:
    """Invoice revision (H-04-T09): reverse the superseded revision's stock, issue the current."""
    old = movements_of(sources.INVOICE_REVISION, previous.public_id, invoice.organisation)
    if old:
        MovementService.reverse(
            old,
            date=old[0].date,
            reason=_("Invoice %(number)s revised as %(revision)s")
            % {
                "number": previous.number_display or invoice.number,
                "revision": revision.number_display,
            },
            module=LockModule.AR,
            user=user,
        )
    issue_revision(invoice, revision, user)


def invoice_voided(invoice: Any, user: Any = ACTING, date: dt.date | None = None) -> None:
    """Invoice void: the current revision's stock comes back on the void date."""
    revision = invoice.current_revision
    if revision is None:
        return
    old = movements_of(sources.INVOICE_REVISION, revision.public_id, invoice.organisation)
    if old:
        MovementService.reverse(
            old,
            date=date or invoice.date,
            reason=_("Invoice %(number)s voided") % {"number": invoice.number},
            module=LockModule.AR,
            user=user,
        )


# ---- credit notes (H-04-T10) ---------------------------------------------------------------------


def set_returns(note: Any, returns: dict[Any, Any]) -> list[Any]:
    """Mark a draft credit note's lines to return to stock: ``{line: location or None}`` (None
    removes the return). Only tracked lines can come back; the location must be active."""
    from numo9.sales.models import CreditNote

    from .models import CreditNoteReturn, InventoryError

    status = CreditNote._base_manager.filter(pk=note.pk).values_list("status", flat=True).first()
    if status not in ("draft", "awaiting_approval"):
        raise InventoryError(
            _("Returns to stock are set before the credit note is approved."),
            code="inventory.return.not_draft",
        )
    for line, location in returns.items():
        if line.document_id != note.pk:
            raise InventoryError(
                _("A line isn't on this credit note."), code="inventory.return.foreign_line"
            )
        CreditNoteReturn._base_manager.filter(line_id=line.pk).delete()
        if location is None:
            continue
        if line.item is None or not line.item.is_tracked:
            raise InventoryError(
                _("Only lines of tracked items can return to stock."),
                code="inventory.return.not_tracked",
            )
        if location.is_archived or location.organisation_id != note.organisation_id:
            raise InventoryError(
                _("Choose an active location of this organisation."),
                code="inventory.return.location",
            )
        CreditNoteReturn._base_manager.create(
            organisation=note.organisation, line=line, location=location
        )
    return list(
        CreditNoteReturn._base_manager.filter(line__document_id=note.pk).select_related(
            "line", "location"
        )
    )


def _original_cost(note: Any, item: Any) -> Decimal | None:
    """The unit cost the credited invoice's current revision issued ``item`` at."""
    invoice = note.invoice if note.invoice_id is not None else None
    revision = invoice.current_revision if invoice is not None else None
    if revision is None:
        return None
    cost = (
        StockMovement._base_manager.filter(
            organisation_id=note.organisation_id,
            source_type=sources.INVOICE_REVISION,
            source_id=str(revision.public_id),
            item_id=item.pk,
            reversal_of__isnull=True,
        )
        .order_by("pk")
        .values_list("unit_cost", flat=True)
        .first()
    )
    return Decimal(cost) if cost is not None else None


def credit_note_posted(note: Any, user: Any = ACTING) -> None:
    """Credit-note approval (H-04-T10): returned lines come back in at the original cost."""
    from .models import CreditNoteReturn

    returns = list(
        CreditNoteReturn._base_manager.filter(line__document_id=note.pk)
        .select_related("line__item", "location")
        .order_by("line__position", "line_id")
    )
    lines = [r for r in returns if r.line.item is not None and r.line.item.is_tracked]
    if not lines:
        return
    MovementService.record(
        [
            MovementLine(
                r.line.item,
                r.location,
                abs(_qty(r.line)),
                MovementType.ISSUE,  # a credit-note return is a negative issue
                unit_cost=_original_cost(note, r.line.item),
                contra_account=cogs_account(r.line.item),
                source_line_id=str(r.line.public_id),
                contact=note.contact,
                description=_("Returned on credit note %(number)s") % {"number": note.number},
            )
            for r in lines
        ],
        date=note.date,
        source_type=sources.CREDIT_NOTE,
        source_id=str(note.public_id),
        narration=_("Stock returned — credit note %(number)s") % {"number": note.number},
        journal_type=JournalType.SALES,
        module=LockModule.AR,
        user=user,
    )


# ---- analytics facts (H-09-T04) ----------------------------------------------------------------


def sales_facts(document: Any) -> None:
    """The incremental update of the sales fact snapshot for a saved invoice or credit note."""
    from numo9.sales.models import CreditNote

    from .analytics_facts import refresh_credit_note, refresh_invoice

    if isinstance(document, CreditNote):
        refresh_credit_note(document)
    else:
        refresh_invoice(document)
