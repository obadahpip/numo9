"""Posting stock adjustments and transfers (H-04-T11).

``post_adjustment(adjustment, user)`` — in one transaction: lock the draft; refuse what can't
post (not a draft; no reason; no lines; a zero quantity); give it its number (``ADJ-0001``,
gap-free under an advisory lock); record one **adjustment movement** per line at the
adjustment's location — a positive line at its typed unit cost, else the costing service's — and
one journal **Dr/Cr Inventory against the reason's account** (H-04-T04) on the adjustment date
through the GL lock date; mark it Posted with who and when.

``post_transfer(transfer, user)`` — the same for a transfer: the two locations differ and are
active; each line is a **paired transfer-out / transfer-in** movement in one transaction (the
transfer nets to zero quantity), the transfer-in at exactly the cost of the transfer-out (the
costing's issue cost, H-05); no journal while both locations post to the same inventory
account. The source is checked like an issue (on hand at the date and every later date); the
destination never refuses.

Lines of batch- or serial-tracked items carry their batches / serial numbers (``tracking``,
H-06-T05) to the movements; a transfer moves the same ones out of the source and into the target.
"""

from __future__ import annotations

import zlib
from decimal import Decimal
from typing import Any

from django.db import connection, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.ledger.models import JournalType
from numo9.ledger.services import ACTING
from numo9.orgsettings.locks import acting_user
from numo9.orgsettings.models import LockModule
from numo9.tenancy.context import org_context

from . import sources
from .models import (
    InventoryError,
    MovementType,
    StockAdjustment,
    StockDocumentStatus,
    StockTransfer,
)
from .movements import MovementLine, MovementService
from .reasons import ensure_reasons, reason_account
from .tracking import Tracking

ADJUSTMENT_PREFIX = "ADJ-"
TRANSFER_PREFIX = "TRF-"


def next_number(model: Any, organisation: Any, prefix: str) -> str:
    """The organisation's next ``prefix`` number (``ADJ-0001``), under a transaction-level
    advisory lock so two postings never take the same one; a rolled-back posting gives it back."""
    key = zlib.crc32(f"{model._meta.label}:{organisation.pk}".encode())
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [key])
    numbers = model._base_manager.filter(
        organisation_id=organisation.pk, number__startswith=prefix
    ).values_list("number", flat=True)
    top = max((int(n[len(prefix) :]) for n in numbers if n[len(prefix) :].isdigit()), default=0)
    return f"{prefix}{top + 1:04d}"


def _refuse(message: str, code: str) -> InventoryError:
    return InventoryError(message, code=code)


def _check_draft(document: Any) -> None:
    if document.status != StockDocumentStatus.DRAFT:
        raise _refuse(
            _("%(document)s is already %(status)s.")
            % {
                "document": str(document),
                "status": str(StockDocumentStatus(document.status).label).lower(),
            },
            "inventory.document.not_draft",
        )


def _mark_posted(document: Any, number: str, person: Any, entry: Any = None) -> None:
    document.number = number
    document.status = StockDocumentStatus.POSTED
    document.posted_at = timezone.now()
    document.posted_by = person if getattr(person, "is_authenticated", False) else None
    if entry is not None:
        document.journal_entry = entry
    document.version += 1
    document.save()


def post_adjustment(adjustment: StockAdjustment, user: Any = ACTING) -> StockAdjustment:
    person = acting_user() if user is ACTING else user
    organisation = adjustment.organisation
    with org_context(organisation), transaction.atomic():
        locked: StockAdjustment = (
            StockAdjustment._base_manager.select_for_update(of=("self",))
            .select_related("location", "reason")
            .get(pk=adjustment.pk)
        )
        _check_draft(locked)
        if locked.reason_id is None:
            raise InventoryError.on(
                "reason",
                _("Choose why the stock is adjusted (count, damage, expiry…)."),
                "inventory.adjustment.reason",
            )
        lines = list(locked.lines.select_related("item", "entered_unit").order_by("position", "pk"))
        if not lines:
            raise _refuse(
                _("Add at least one line to the adjustment."), "inventory.adjustment.empty"
            )
        for line in lines:
            if not line.base_qty:
                raise _refuse(
                    _("Line %(line)s: enter a quantity other than zero (+ in, − out).")
                    % {"line": line.position + 1},
                    "inventory.adjustment.zero",
                )
        ensure_reasons(organisation)
        reason = locked.reason
        assert reason is not None  # noqa: S101 — checked above
        account = reason_account(reason)
        number = next_number(StockAdjustment, organisation, ADJUSTMENT_PREFIX)
        done = MovementService.record(
            [
                MovementLine(
                    line.item,
                    locked.location,
                    Decimal(line.base_qty or 0),
                    MovementType.ADJUSTMENT,
                    unit_cost=(
                        line.unit_cost
                        if line.unit_cost is not None and Decimal(line.base_qty or 0) > 0
                        else None
                    ),
                    contra_account=account,
                    source_line_id=str(line.public_id),
                    description=line.description or f"{number} · {reason.label}",
                    tracking=Tracking.parse(line.tracking),
                )
                for line in lines
            ],
            date=locked.date,
            source_type=sources.ADJUSTMENT,
            source_id=str(locked.public_id),
            narration=_("Stock adjustment %(number)s — %(reason)s")
            % {"number": number, "reason": reason.label},
            journal_type=JournalType.ADJUSTMENT,
            module=LockModule.GL,
            user=person,
        )
        _mark_posted(locked, number, person, done.journal_entry)
        return locked


def post_transfer(transfer: StockTransfer, user: Any = ACTING) -> StockTransfer:
    person = acting_user() if user is ACTING else user
    organisation = transfer.organisation
    with org_context(organisation), transaction.atomic():
        locked: StockTransfer = (
            StockTransfer._base_manager.select_for_update(of=("self",))
            .select_related("from_location", "to_location")
            .get(pk=transfer.pk)
        )
        _check_draft(locked)
        source, target = locked.from_location, locked.to_location
        if source.pk == target.pk:
            raise InventoryError.on(
                "to_location",
                _("Choose a destination other than the source."),
                "inventory.transfer.same_location",
            )
        lines = list(locked.lines.select_related("item").order_by("position", "pk"))
        if not lines:
            raise _refuse(_("Add at least one line to the transfer."), "inventory.transfer.empty")
        number = next_number(StockTransfer, organisation, TRANSFER_PREFIX)
        pairs: list[MovementLine] = []
        for line in lines:
            qty = Decimal(line.base_qty or 0)
            if qty <= 0:
                raise _refuse(
                    _("Line %(line)s: transfer a quantity above zero.")
                    % {"line": line.position + 1},
                    "inventory.transfer.quantity",
                )
            text = line.description or f"{number} · {source.code} → {target.code}"
            tracking = Tracking.parse(line.tracking)
            pairs.append(
                MovementLine(
                    line.item,
                    source,
                    -qty,
                    MovementType.TRANSFER_OUT,
                    source_line_id=str(line.public_id),
                    description=text,
                    tracking=tracking,
                )
            )
            pairs.append(
                MovementLine(
                    line.item,
                    target,
                    qty,
                    MovementType.TRANSFER_IN,
                    source_line_id=str(line.public_id),
                    description=text,
                    tracking=tracking,
                )
            )
        MovementService.record(
            pairs,
            date=locked.date,
            source_type=sources.TRANSFER,
            source_id=str(locked.public_id),
            narration=_("Stock transfer %(number)s") % {"number": number},
            journal_type=JournalType.TRANSFER,
            module=LockModule.GL,
            user=person,
        )
        _mark_posted(locked, number, person)
        return locked


# ---- reversal (H-04-T12) -----------------------------------------------------------------------


def reverse_document(
    document: StockAdjustment | StockTransfer,
    user: Any = ACTING,
    *,
    reason: str,
    date: Any = None,
) -> StockAdjustment | StockTransfer:
    """Reverse a posted adjustment or transfer: its movements are reversed (opposite movements
    at the same costs) with the reversal of its journal, on ``date`` (the document's date by
    default) through the GL lock; the document becomes Reversed with who, when and why. A reason
    is required; a reversed document can't be reversed again. Reversing a transfer needs the
    stock still at the destination (checked like an issue)."""
    from .sales_hooks import movements_of

    person = acting_user() if user is ACTING else user
    model = type(document)
    organisation = document.organisation
    source_type = sources.ADJUSTMENT if model is StockAdjustment else sources.TRANSFER
    with org_context(organisation), transaction.atomic():
        locked = model._base_manager.select_for_update().get(pk=document.pk)
        if locked.status != StockDocumentStatus.POSTED:
            raise _refuse(
                _("Only a posted document can be reversed: %(document)s is %(status)s.")
                % {
                    "document": str(locked),
                    "status": str(StockDocumentStatus(locked.status).label).lower(),
                },
                "inventory.document.not_reversible",
            )
        day = date or locked.date
        done = MovementService.reverse(
            movements_of(source_type, str(locked.public_id), organisation),
            date=day,
            reason=reason,
            module=LockModule.GL,
            user=person,
        )
        locked.status = StockDocumentStatus.REVERSED
        locked.reversed_at = timezone.now()
        locked.reversed_by = person if getattr(person, "is_authenticated", False) else None
        locked.reversal_reason = " ".join(reason.split())
        locked.reversal_date = day
        if isinstance(locked, StockAdjustment):
            locked.reversal_entry = done.journal_entry
        locked.version += 1
        locked.save()
        return locked
