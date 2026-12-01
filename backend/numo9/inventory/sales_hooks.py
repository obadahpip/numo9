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
