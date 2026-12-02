"""The stock-take workflow (H-07-T10): start (snapshot), count, submit, approve → a "count"
adjustment; segregation of duties.

- ``create(organisation, location, user, blind=True, notes="")`` — a draft for an active location;
- ``start(take, user)`` — draft → **counting**: numbered ``ST-0001`` (gap-free, under the
  document numbering lock), ``started_at`` stamped and the **snapshot** taken — one line per
  item with stock there (on hand ≠ 0) for untracked-mode items, per **batch** with stock there
  for batch items, per **serial number** in stock there for serial items, each with its system
  quantity. **Nothing is frozen**: sales, receipts and transfers continue during the count;
- ``count(take, user, entries)`` — counting only: ``(line, qty)`` pairs set the counted quantity
  (>= 0, the item's base unit, six decimals) with who and when; ``add_line(take, user, item,
  qty, batch=…, serial=…)`` adds what was found but not in the snapshot (system quantity 0 at the
  start — it had none, else it would be in the snapshot); a batch / serial is named by its
  number (a new number for a found batch, an existing serial);
- ``submit(take, user, zero_uncounted=False)`` — counting → **submitted**: refused while lines
  are uncounted (``inventory.stocktake.uncounted``) unless ``zero_uncounted`` (they count 0);
  computes **moved** (the line's movements at the location created after the start: Σ quantities;
  Σ batch link quantities for a batch line; ±1 per serial link for a serial line), **expected**
  (snapshot + moved) and **variance** (counted − expected);
- ``reopen(take, user)`` — submitted → counting (recount);
- ``approve(take, user)`` — submitted → **approved**: with the organisation's "a different person
  approves stock takes" setting on (default), the person who submitted it or counted a line can't
  approve (403 ``inventory.stocktake.same_person``); moved / expected / variance are recomputed
  (movements may have happened since the submission), then the non-zero variances post as **one
  stock adjustment** at the location with reason **count**, dated the organisation's today,
  reference the stock take's number, each line with its batch / serial (``tracking``) — through
  ``documents.post_adjustment`` (movements, journal Dr/Cr Inventory vs the count reason's
  account, lock dates); no adjustment when every variance is zero;
- ``cancel(take, user)`` — anything but approved / cancelled → cancelled (no stock effect).

Every step runs in one transaction on the locked stock take and bumps its ``version``; a step in
the wrong status answers 409 ``inventory.stocktake.status``.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.ledger.services import ACTING
from numo9.orgsettings.locks import acting_user
from numo9.tenancy.context import org_context

from .models import (
    QTY_PLACES,
    BatchLevel,
    InventoryError,
    Location,
    ReasonCode,
    SerialNumber,
    SerialStatus,
    StockLevel,
    StockMovement,
    StockMovementBatch,
    StockMovementSerial,
    StockTake,
    StockTakeLine,
    StockTakeStatus,
)
from .stock import item_label

PREFIX = "ST-"
ZERO = Decimal(0)
_QUANTUM = Decimal(1).scaleb(-QTY_PLACES)


class StockTakeRefused(InventoryError):
    """A refused stock-take step; ``status_code`` is its HTTP status."""

    def __init__(self, message: str, code: str, status_code: int = 409) -> None:
        super().__init__(message, code=code)
        self.status_code = status_code


def _person(user: Any) -> Any:
    who = acting_user() if user is ACTING else user
    return who if getattr(who, "is_authenticated", False) else None


def _locked(take: StockTake) -> StockTake:
    found: StockTake = (
        StockTake._base_manager.select_for_update(of=("self",))
        .select_related("location", "organisation")
        .get(pk=take.pk)
    )
    return found


def _expect(take: StockTake, *statuses: str) -> None:
    if take.status not in statuses:
        raise StockTakeRefused(
            _("%(take)s is %(status)s: that step isn't possible now.")
            % {
                "take": str(take),
                "status": str(StockTakeStatus(take.status).label).lower(),
            },
            "inventory.stocktake.status",
        )


def _quantity(value: Any) -> Decimal:
    try:
        qty = Decimal(str(value))
    except ArithmeticError:
        qty = Decimal("NaN")
    if not qty.is_finite() or qty < 0:
        raise InventoryError.on(
            "counted_qty",
            _("Enter the quantity counted: zero or more."),
            "inventory.stocktake.quantity",
        )
    if qty != qty.quantize(_QUANTUM):
        raise InventoryError.on(
            "counted_qty",
            _("Use at most %(places)s decimals for a stock quantity.") % {"places": QTY_PLACES},
            "inventory.stock.quantity_precision",
        )
    return qty


def _saved(take: StockTake) -> StockTake:
    take.version += 1
    take.save()
    return take


def create(
    organisation: Any,
    location: Location,
    user: Any = ACTING,
    *,
    blind: bool = True,
    notes: str = "",
) -> StockTake:
    if location.organisation_id != organisation.pk or location.deleted_at is not None:
        raise InventoryError.on(
            "location", _("Choose a location of this organisation."), "inventory.stocktake.location"
        )
    if location.is_archived:
        raise InventoryError.on(
            "location",
            _("%(location)s is archived: choose an active location.") % {"location": location.name},
            "inventory.stocktake.location",
        )
    with org_context(organisation):
        made = StockTake(
            organisation=organisation,
            location=location,
            blind=blind,
            notes=notes,
            created_by=_person(user),
        )
        made.save()
        return made


def snapshot(organisation: Any, location: Location) -> list[StockTakeLine]:
    """The lines of a new count: what the location holds now (module docstring)."""
    from numo9.items.models import TrackingMode

    lines: list[StockTakeLine] = []
    common = {"organisation": organisation}
    for level in (
        StockLevel._base_manager.filter(organisation_id=organisation.pk, location_id=location.pk)
        .exclude(qty_on_hand=0)
        .select_related("item")
        .order_by("item__code")
    ):
        if level.item.tracking_mode == TrackingMode.NONE:
            lines.append(
                StockTakeLine(**common, item=level.item, snapshot_qty=Decimal(level.qty_on_hand))
            )
    for held in (
        BatchLevel._base_manager.filter(organisation_id=organisation.pk, location_id=location.pk)
        .exclude(qty=0)
        .select_related("item", "batch")
        .order_by("item__code", "batch__number")
    ):
        lines.append(
            StockTakeLine(
                **common, item=held.item, batch=held.batch, snapshot_qty=Decimal(held.qty)
            )
        )
    for serial in (
        SerialNumber._base_manager.filter(
            organisation_id=organisation.pk, location_id=location.pk, status=SerialStatus.IN_STOCK
        )
        .select_related("item")
        .order_by("item__code", "number")
    ):
        lines.append(
            StockTakeLine(**common, item=serial.item, serial=serial, snapshot_qty=Decimal(1))
        )
    lines.sort(
        key=lambda line: (
            line.item.code,
            line.batch.number if line.batch else "",
            line.serial.number if line.serial else "",
        )
    )
    for position, line in enumerate(lines):
        line.position = position
    return lines


def start(take: StockTake, user: Any = ACTING) -> StockTake:
    from .documents import next_number

    organisation = take.organisation
    with org_context(organisation), transaction.atomic():
        locked = _locked(take)
        _expect(locked, StockTakeStatus.DRAFT)
        if locked.location.is_archived:
            raise StockTakeRefused(
                _("%(location)s is archived: restore it before counting.")
                % {"location": locked.location.name},
                "inventory.stocktake.location",
            )
        lines = snapshot(organisation, locked.location)
        for line in lines:
            line.stock_take = locked
        StockTakeLine._base_manager.bulk_create(lines)
        locked.number = next_number(StockTake, organisation, PREFIX)
        locked.status = StockTakeStatus.COUNTING
        locked.started_at = timezone.now()
        locked.started_by = _person(user)
        return _saved(locked)


def count(take: StockTake, user: Any, entries: Iterable[tuple[StockTakeLine, Any]]) -> StockTake:
    organisation = take.organisation
    person = _person(user)
    with org_context(organisation), transaction.atomic():
        locked = _locked(take)
        _expect(locked, StockTakeStatus.COUNTING)
        now = timezone.now()
        for line, value in entries:
            if line.stock_take_id != locked.pk:
                raise InventoryError.on(
                    "line", _("That line isn't on this stock take."), "inventory.stocktake.line"
                )
            StockTakeLine._base_manager.filter(pk=line.pk).update(
                counted_qty=_quantity(value), counted_by=person, counted_at=now, updated_at=now
            )
        return _saved(locked)


def add_line(
    take: StockTake,
    user: Any,
    item: Any,
    qty: Any,
    *,
    batch: str | None = None,
    serial: str | None = None,
) -> StockTakeLine:
    """A line for something found that isn't in the snapshot (system quantity 0 at the start)."""
    from numo9.items.models import TrackingMode

    from .models import Batch

    organisation = take.organisation
    with org_context(organisation), transaction.atomic():
        locked = _locked(take)
        _expect(locked, StockTakeStatus.COUNTING)
        if item.organisation_id != organisation.pk or not item.is_tracked:
            raise InventoryError.on(
                "item",
                _("%(item)s isn't tracked stock: only tracked items are counted.")
                % {"item": item.code},
                "inventory.stocktake.item",
            )
        mode = item.tracking_mode
        found_batch = found_serial = None
        if mode == TrackingMode.BATCH:
            number = (batch or "").strip()
            if not number:
                raise InventoryError.on(
                    "batch",
                    _("%(item)s is batch-tracked: enter the batch number.")
                    % {"item": item_label(item)},
                    "inventory.stocktake.batch_required",
                )
            found_batch = Batch._base_manager.filter(item_id=item.pk, number=number).first()
            if found_batch is None:
                found_batch = Batch(organisation=organisation, item=item, number=number)
                found_batch.save()
        elif mode == TrackingMode.SERIAL:
            number = (serial or "").strip()
            found_serial = SerialNumber._base_manager.filter(item_id=item.pk, number=number).first()
            if found_serial is None:
                raise InventoryError.on(
                    "serial",
                    _("Serial %(serial)s of %(item)s isn't known: receive it first.")
                    % {"serial": number or "—", "item": item_label(item)},
                    "inventory.stocktake.serial_unknown",
                )
        exists = StockTakeLine._base_manager.filter(
            stock_take_id=locked.pk, item_id=item.pk, batch=found_batch, serial=found_serial
        ).first()
        if exists is not None:
            raise InventoryError.on(
                "item",
                _("%(item)s is already on this stock take: change its count instead.")
                % {"item": item_label(item)},
                "inventory.stocktake.duplicate",
            )
        made = StockTakeLine(
            organisation=organisation,
            stock_take=locked,
            position=locked.lines.count(),
            item=item,
            batch=found_batch,
            serial=found_serial,
            snapshot_qty=ZERO,
            counted_qty=_quantity(qty),
            counted_by=_person(user),
            counted_at=timezone.now(),
        )
        made.save()
        _saved(locked)
        return made


def moved_since_start(take: StockTake, lines: Sequence[StockTakeLine]) -> dict[int, Decimal]:
    """Per line: its movements at the location created after the start (module docstring)."""
    after = {
        "organisation_id": take.organisation_id,
        "location_id": take.location_id,
        "created_at__gt": take.started_at,
    }
    plain = {
        int(row["item_id"]): Decimal(row["qty"] or 0)
        for row in StockMovement._base_manager.filter(**after)
        .values("item_id")
        .annotate(qty=Sum("base_qty"))
        .order_by()
    }
    batches = {
        int(row["batch_id"]): Decimal(row["qty"] or 0)
        for row in StockMovementBatch._base_manager.filter(
            **{f"movement__{k}": v for k, v in after.items()}
        )
        .values("batch_id")
        .annotate(qty=Sum("qty"))
        .order_by()
    }
    serials: dict[int, Decimal] = {}
    for serial_id, qty in StockMovementSerial._base_manager.filter(
        **{f"movement__{k}": v for k, v in after.items()}
    ).values_list("serial_id", "movement__base_qty"):
        serials[int(serial_id)] = serials.get(int(serial_id), ZERO) + (1 if qty > 0 else -1)
    moved: dict[int, Decimal] = {}
    for line in lines:
        if line.batch_id is not None:
            moved[line.pk] = batches.get(int(line.batch_id), ZERO)
        elif line.serial_id is not None:
            moved[line.pk] = serials.get(int(line.serial_id), ZERO)
        else:
            moved[line.pk] = plain.get(int(line.item_id), ZERO)
    return moved


def _compute(take: StockTake) -> list[StockTakeLine]:
    lines = list(take.lines.select_related("item", "batch", "serial").order_by("position", "pk"))
    moved = moved_since_start(take, lines)
    for line in lines:
        line.moved_qty = moved[line.pk]
        line.expected_qty = Decimal(line.snapshot_qty) + line.moved_qty
        line.variance = Decimal(line.counted_qty or 0) - line.expected_qty
        line.save(update_fields=["moved_qty", "expected_qty", "variance", "updated_at"])
    return lines


def submit(take: StockTake, user: Any = ACTING, *, zero_uncounted: bool = False) -> StockTake:
    organisation = take.organisation
    with org_context(organisation), transaction.atomic():
        locked = _locked(take)
        _expect(locked, StockTakeStatus.COUNTING)
        open_lines = locked.lines.filter(counted_qty__isnull=True)
        missing = open_lines.count()
        if missing and not zero_uncounted:
            raise StockTakeRefused(
                _(
                    "%(count)s lines aren't counted yet. Count them, or submit with "
                    "“count the rest as zero”."
                )
                % {"count": missing},
                "inventory.stocktake.uncounted",
            )
        if missing:
            open_lines.update(counted_qty=ZERO, counted_by=_person(user), counted_at=timezone.now())
        _compute(locked)
        locked.status = StockTakeStatus.SUBMITTED
        locked.submitted_at = timezone.now()
        locked.submitted_by = _person(user)
        return _saved(locked)


def reopen(take: StockTake, user: Any = ACTING) -> StockTake:
    with org_context(take.organisation), transaction.atomic():
        locked = _locked(take)
        _expect(locked, StockTakeStatus.SUBMITTED)
        locked.status = StockTakeStatus.COUNTING
        locked.submitted_at = None
        locked.submitted_by = None
        return _saved(locked)


def counters(take: StockTake) -> set[int]:
    """The people who counted: who submitted it and who counted a line."""
    people = set(
        take.lines.exclude(counted_by__isnull=True).values_list("counted_by_id", flat=True)
    )
    if take.submitted_by_id is not None:
        people.add(take.submitted_by_id)
    return {int(pk) for pk in people}


def check_separate_approver(take: StockTake, user: Any) -> None:
    from .fefo import tracking_settings

    person = _person(user)
    if not tracking_settings(take.organisation).stock_take_separate_approver:
        return
    if person is not None and person.pk in counters(take):
        raise StockTakeRefused(
            _("You counted %(take)s, so someone else has to approve it.") % {"take": str(take)},
            "inventory.stocktake.same_person",
            status_code=403,
        )


def _tracking(line: StockTakeLine, qty: Decimal) -> dict[str, Any]:
    if line.batch is not None:
        return {"batches": [{"number": line.batch.number, "qty": f"{abs(qty).normalize():f}"}]}
    if line.serial is not None:
        return {"serials": [line.serial.number]}
    return {}


def approve(take: StockTake, user: Any = ACTING) -> StockTake:
    from numo9.orgsettings.locks import local_date

    from .documents import post_adjustment
    from .models import AdjustmentReason, StockAdjustment, StockAdjustmentLine
    from .reasons import ensure_reasons

    organisation = take.organisation
    person = _person(user)
    with org_context(organisation), transaction.atomic():
        locked = _locked(take)
        _expect(locked, StockTakeStatus.SUBMITTED)
        check_separate_approver(locked, person)
        lines = [line for line in _compute(locked) if line.variance]
        if lines:
            ensure_reasons(organisation)
            reason = AdjustmentReason._base_manager.get(
                organisation_id=organisation.pk, code=ReasonCode.COUNT, deleted_at__isnull=True
            )
            adjustment = StockAdjustment(
                organisation=organisation,
                date=local_date(organisation, timezone.now()),
                location=locked.location,
                reason=reason,
                reference=locked.number,
                notes=_("Variances of stock take %(number)s") % {"number": locked.number},
                created_by=person,
            )
            adjustment.save()
            for position, line in enumerate(lines):
                assert line.variance is not None  # noqa: S101 — filtered above
                StockAdjustmentLine(
                    organisation=organisation,
                    adjustment=adjustment,
                    position=position,
                    item=line.item,
                    entered_unit=line.item.base_unit,
                    quantity=line.variance,
                    description=_("Count %(number)s") % {"number": locked.number},
                    tracking=_tracking(line, line.variance),
                ).save()
            locked.adjustment = post_adjustment(adjustment, person)
        locked.status = StockTakeStatus.APPROVED
        locked.approved_at = timezone.now()
        locked.approved_by = person
        return _saved(locked)


def cancel(take: StockTake, user: Any = ACTING) -> StockTake:
    with org_context(take.organisation), transaction.atomic():
        locked = _locked(take)
        _expect(locked, StockTakeStatus.DRAFT, StockTakeStatus.COUNTING, StockTakeStatus.SUBMITTED)
        locked.status = StockTakeStatus.CANCELLED
        locked.cancelled_at = timezone.now()
        return _saved(locked)
