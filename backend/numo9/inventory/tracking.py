"""Batches and serial numbers on stock movements (H-06-T05).

Every movement of a **batch- or serial-tracked** item (``Item.tracking_mode``, H-06-T02) says
which batches or serial numbers moved: ``MovementLine.tracking`` is a ``Tracking`` — batch picks
(number, quantity in the base unit and, on a receipt, manufacture / expiry dates) or serial
numbers. ``MovementService`` opens a ``TrackingSession`` per call, in its transaction:

1. ``prepare(lines, quantities)`` — before the movements are saved — checks and plans each line
   in order (a transfer-out then its transfer-in work on the state the previous line left):

   - **batch** — the picks add up to the line's quantity; a line bringing stock in (quantity
     > 0) names new batches (created, with their dates; expiry not before manufacture) or
     existing ones (dates must agree; missing dates are filled in); a line taking stock out
     picks existing batches with enough at the location (batch quantity per location ≥ 0, read
     under a row lock);
   - **serial** — the quantity is a whole number equal to the count of distinct serial numbers;
     in: each serial is new or not in stock (a returned serial re-enters stock) and goes in
     stock at the location; out: each serial is in stock at the location and becomes issued
     (scrapped for an adjustment).

   A line without tracking takes, in order: the reversed movement's (a reversal moves exactly
   what the original moved), its transfer-out's (the transfer-in of the same line), the
   ``LineTracking`` chosen for its source line (goods receipts, invoices, credit notes), the
   tracking of the same document line's reversed movement (an invoice revision re-issuing an
   unchanged line), and —
   for batches going out — the first-expiry-first-out suggestion (H-06-T07, ``fefo``).
   Otherwise it is refused: a receipt of a serial item without its serial numbers is not
   recorded. An expired batch issued warns or is refused (organisation setting, ``fefo``).

2. ``finish(rows)`` — once the movements exist — writes the serial numbers (status, location,
   last movement), the movement links (``StockMovementBatch`` / ``StockMovementSerial``), the
   batch levels and removes the ``LineTracking`` rows it used.

A failure raises ``InventoryError`` (400: missing or wrong tracking) or ``TrackingConflict``
(409: a serial not in stock, a batch without enough), and the caller's transaction rolls
everything back. Serial rows are read under a row lock (H-06-T06), loaded together in id order at
the start of ``prepare``.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from django.utils.translation import gettext as _

from .models import (
    QTY_PLACES,
    Batch,
    BatchLevel,
    InventoryError,
    LineTracking,
    MovementType,
    SerialNumber,
    SerialStatus,
    StockMovement,
    StockMovementBatch,
    StockMovementSerial,
)
from .stock import item_label

ZERO = Decimal(0)
_QUANTUM = Decimal(1).scaleb(-QTY_PLACES)
#: Serial numbers / batch numbers: at most this many characters (the columns).
NUMBER_MAX = 64


class TrackingConflict(InventoryError):
    """A serial number not in stock where it should be, a batch without enough at the location
    (HTTP 409, like insufficient stock)."""

    status_code = 409


@dataclass(frozen=True)
class BatchPick:
    """A batch and the quantity of it (base unit, > 0) a movement moves."""

    number: str
    qty: Decimal
    mfg_date: dt.date | None = None
    expiry_date: dt.date | None = None


@dataclass(frozen=True)
class Tracking:
    """The batches or serial numbers of one movement line (module docstring)."""

    batches: tuple[BatchPick, ...] = ()
    serials: tuple[str, ...] = ()

    @property
    def empty(self) -> bool:
        return not self.batches and not self.serials

    @classmethod
    def parse(cls, data: Any) -> Tracking | None:
        """``{"batches": [{"number", "qty", "mfg_date", "expiry_date"}], "serials": [...]}``
        (the API's and the document lines' shape) → a ``Tracking``; None when empty."""
        if not data:
            return None
        if not isinstance(data, dict):
            raise _invalid(_("Batches and serial numbers must be a set of named values."))
        batches = tuple(_pick(row) for row in data.get("batches") or [])
        raw = data.get("serials") or []
        if not isinstance(raw, list):
            raise _invalid(_("Serial numbers must be a list."))
        serials = tuple(_number(value, _("serial number")) for value in raw)
        made = cls(batches, serials)
        return None if made.empty else made

    def as_json(self) -> dict[str, Any]:
        body: dict[str, Any] = {}
        if self.batches:
            body["batches"] = [
                {
                    "number": pick.number,
                    "qty": f"{pick.qty.normalize():f}",
                    "mfg_date": pick.mfg_date.isoformat() if pick.mfg_date else None,
                    "expiry_date": pick.expiry_date.isoformat() if pick.expiry_date else None,
                }
                for pick in self.batches
            ]
        if self.serials:
            body["serials"] = list(self.serials)
        return body


def _invalid(message: str) -> InventoryError:
    return InventoryError(message, code="inventory.tracking.invalid")


def _number(value: Any, what: str) -> str:
    text = " ".join(str(value if value is not None else "").split())
    if not text:
        raise _invalid(_("Enter the %(what)s.") % {"what": what})
    if len(text) > NUMBER_MAX:
        raise _invalid(
            _("A %(what)s has at most %(max)s characters: %(value)s")
            % {"what": what, "max": NUMBER_MAX, "value": text[:20] + "…"}
        )
    return text


def _date(value: Any) -> dt.date | None:
    if value in (None, ""):
        return None
    if isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(str(value))
    except ValueError:
        raise _invalid(_("Enter dates as YYYY-MM-DD.")) from None


def _pick(row: Any) -> BatchPick:
    if not isinstance(row, dict):
        raise _invalid(_("Each batch needs a number and a quantity."))
    try:
        qty = Decimal(str(row.get("qty", "")).strip())
    except (InvalidOperation, ValueError):
        raise _invalid(_("Enter the quantity of each batch.")) from None
    if not qty.is_finite() or qty <= 0 or qty != qty.quantize(_QUANTUM):
        raise _invalid(_("Enter a quantity above zero for each batch."))
    return BatchPick(
        _number(row.get("number"), _("batch number")),
        qty,
        _date(row.get("mfg_date")),
        _date(row.get("expiry_date")),
    )


@dataclass
class _Plan:
    """What one movement line moves: batches with signed quantities, or serial numbers."""

    batches: list[tuple[Batch, Decimal]] = field(default_factory=list)
    serials: list[SerialNumber] = field(default_factory=list)
    tracking: Tracking | None = None

    @property
    def batch_ref(self) -> str | None:
        return self.batches[0][0].number if len(self.batches) == 1 else None

    @property
    def serial_ref(self) -> str | None:
        return self.serials[0].number if len(self.serials) == 1 else None


class TrackingSession:
    """Batches and serial numbers of one ``MovementService`` call (module docstring)."""

    def __init__(self, organisation: Any, date: dt.date, source_type: str) -> None:
        self.organisation = organisation
        self.date = date
        self.source_type = source_type
        self.plans: list[_Plan | None] = []
        self.warnings: list[dict[str, str]] = []
        self._serials: dict[tuple[int, str], SerialNumber] = {}
        self._last: dict[tuple[int, str], int] = {}
        self._deltas: dict[tuple[int, int], Decimal] = defaultdict(Decimal)
        self._batches: dict[int, Batch] = {}
        self._used: list[int] = []
        self._lines: list[Any] = []
        self._policy: str | None = None

    # ---- prepare -----------------------------------------------------------------------------

    def prepare(
        self, lines: Sequence[Any], quantities: Sequence[Decimal], *, outbound_first: bool = False
    ) -> list[_Plan | None]:
        """Plan every line (``outbound_first``: lines taking stock out before lines bringing it
        in — a reversal of a transfer takes the goods back from the destination first)."""
        self._lines = list(lines)
        self.plans = [None] * len(self._lines)
        self._load_serials(lines)
        order = list(range(len(self._lines)))
        if outbound_first:
            order.sort(key=lambda i: Decimal(quantities[i]) > 0)
        for index in order:
            self.plans[index] = self._plan(index, self._lines[index], Decimal(quantities[index]))
        return self.plans

    def _plan(self, index: int, line: Any, qty: Decimal) -> _Plan | None:
        mode = getattr(line.item, "tracking_mode", "none")
        given = line.tracking if line.tracking is not None and not line.tracking.empty else None
        if line.type == MovementType.REVALUATION or qty == 0:
            return None
        if mode not in ("batch", "serial"):
            if given is not None:
                raise InventoryError(
                    _("%(item)s isn't tracked by batch or serial number: clear them.")
                    % {"item": item_label(line.item)},
                    code="inventory.tracking.not_tracked",
                )
            return None
        tracking = given or self._implicit(index, line, qty, mode)
        plan = _Plan(tracking=tracking)
        if mode == "batch":
            if tracking.serials:
                raise _invalid(
                    _("%(item)s is tracked by batch: enter batches, not serial numbers.")
                    % {"item": item_label(line.item)}
                )
            self._plan_batches(plan, line, qty, tracking)
        else:
            if tracking.batches:
                raise _invalid(
                    _("%(item)s is tracked by serial number: enter serial numbers, not batches.")
                    % {"item": item_label(line.item)}
                )
            self._plan_serials(index, plan, line, qty, tracking)
        return plan

    def _implicit(self, index: int, line: Any, qty: Decimal, mode: str) -> Tracking:
        if line.reversal_of is not None:
            return reversed_tracking(line.reversal_of)
        if line.type == MovementType.TRANSFER_IN:
            for earlier in range(index - 1, -1, -1):
                previous, plan = self._lines[earlier], self.plans[earlier]
                if (
                    plan is not None
                    and plan.tracking is not None
                    and previous.type == MovementType.TRANSFER_OUT
                    and previous.item.pk == line.item.pk
                    and str(previous.source_line_id or "") == str(line.source_line_id or "")
                ):
                    return plan.tracking
        pending = self._pending(line)
        if pending is not None:
            return pending
        replaced = self._replaced(line, qty)
        if replaced is not None:
            return replaced
        if mode == "batch" and qty < 0:
            return self._suggested(line, -qty)
        count = f"{abs(qty).normalize():f}"
        if mode == "serial":
            raise InventoryError(
                _("%(item)s is tracked by serial number: enter its %(count)s serial numbers.")
                % {"item": item_label(line.item), "count": count},
                code="inventory.tracking.serials_required",
            )
        raise InventoryError(
            _("%(item)s is tracked by batch: enter the batches of the %(count)s moved.")
            % {"item": item_label(line.item), "count": count},
            code="inventory.tracking.batches_required",
        )

    def _replaced(self, line: Any, qty: Decimal) -> Tracking | None:
        """A document line moved again after its earlier movement was reversed (an invoice
        revision re-issues its lines, D-03b / H-04-T09): the same batches / serial numbers, when
        the quantity is unchanged."""
        if not line.source_line_id:
            return None
        earlier = (
            StockMovement._base_manager.filter(
                organisation_id=self.organisation.pk,
                item_id=line.item.pk,
                source_type=self.source_type,
                source_line_id=str(line.source_line_id),
                reversal_of__isnull=True,
                reversed_by__isnull=False,
                base_qty=qty,
            )
            .order_by("-pk")
            .first()
        )
        if earlier is None:
            return None
        found = reversed_tracking(earlier)
        return None if found.empty else found

    def _pending(self, line: Any) -> Tracking | None:
        if not line.source_line_id:
            return None
        row = (
            LineTracking._base_manager.filter(
                organisation_id=self.organisation.pk,
                source_type=self.source_type,
                source_line_id=str(line.source_line_id),
            )
            .select_for_update()
            .first()
        )
        if row is None:
            return None
        self._used.append(row.pk)
        return Tracking.parse(row.tracking) or Tracking()

    def _suggested(self, line: Any, qty: Decimal) -> Tracking:
        """Batches going out without picks: first-expiry-first-out (H-06-T07)."""
        from .fefo import suggest

        found = suggest(line.item, line.location, qty, self.date, pending=self._deltas)
        if found.shortfall > 0:
            raise TrackingConflict(
                _(
                    "%(item)s: only %(available)s in unexpired batches at %(location)s, "
                    "%(qty)s needed. Pick the batches."
                )
                % {
                    "item": item_label(line.item),
                    "available": f"{(qty - found.shortfall).normalize():f}",
                    "location": line.location.code,
                    "qty": f"{qty.normalize():f}",
                },
                code="inventory.batch.insufficient",
            )
        return Tracking(tuple(BatchPick(s.batch.number, s.take) for s in found.rows if s.take))

    def _plan_batches(self, plan: _Plan, line: Any, qty: Decimal, tracking: Tracking) -> None:
        total = sum((pick.qty for pick in tracking.batches), ZERO)
        if total != abs(qty):
            raise InventoryError(
                _("%(item)s: the batches add up to %(total)s, the line moves %(qty)s.")
                % {
                    "item": item_label(line.item),
                    "total": f"{total.normalize():f}",
                    "qty": f"{abs(qty).normalize():f}",
                },
                code="inventory.tracking.batch_qty",
            )
        numbers = [pick.number for pick in tracking.batches]
        if len(set(numbers)) != len(numbers):
            raise _invalid(
                _("%(item)s: each batch once per line.") % {"item": item_label(line.item)}
            )
        for pick in tracking.batches:
            if qty > 0:
                batch = self._receive_batch(line, pick)
                self._deltas[(batch.pk, line.location.pk)] += pick.qty
                plan.batches.append((batch, pick.qty))
            else:
                batch = self._issue_batch(line, pick)
                self._deltas[(batch.pk, line.location.pk)] -= pick.qty
                plan.batches.append((batch, -pick.qty))

    def _receive_batch(self, line: Any, pick: BatchPick) -> Batch:
        if pick.mfg_date and pick.expiry_date and pick.expiry_date < pick.mfg_date:
            raise InventoryError(
                _("Batch %(batch)s: the expiry date is before the manufacture date.")
                % {"batch": pick.number},
                code="inventory.batch.dates",
            )
        batch = (
            Batch._base_manager.select_for_update()
            .filter(organisation_id=self.organisation.pk, item_id=line.item.pk, number=pick.number)
            .first()
        )
        if batch is None:
            batch = Batch(
                organisation=self.organisation,
                item=line.item,
                number=pick.number,
                mfg_date=pick.mfg_date,
                expiry_date=pick.expiry_date,
            )
            batch.save()
        else:
            changed = []
            for name in ("mfg_date", "expiry_date"):
                given, known = getattr(pick, name), getattr(batch, name)
                if given is not None and known is not None and given != known:
                    raise InventoryError(
                        _(
                            "Batch %(batch)s of %(item)s already has the %(what)s %(known)s: "
                            "use that date, or another batch number."
                        )
                        % {
                            "batch": pick.number,
                            "item": item_label(line.item),
                            "what": _("manufacture date")
                            if name == "mfg_date"
                            else _("expiry date"),
                            "known": known.isoformat(),
                        },
                        code="inventory.batch.dates_differ",
                    )
                if given is not None and known is None:
                    setattr(batch, name, given)
                    changed.append(name)
            if changed:
                batch.save(update_fields=[*changed, "updated_at"])
        self._batches[batch.pk] = batch
        return batch

    def _issue_batch(self, line: Any, pick: BatchPick) -> Batch:
        batch = (
            Batch._base_manager.filter(
                organisation_id=self.organisation.pk, item_id=line.item.pk, number=pick.number
            )
            .order_by("pk")
            .first()
        )
        if batch is None:
            raise InventoryError(
                _("%(item)s has no batch %(batch)s.")
                % {"item": item_label(line.item), "batch": pick.number},
                code="inventory.batch.unknown",
            )
        level = (
            BatchLevel._base_manager.select_for_update()
            .filter(batch_id=batch.pk, location_id=line.location.pk)
            .values_list("qty", flat=True)
            .first()
        )
        available = Decimal(level or 0) + self._deltas[(batch.pk, line.location.pk)]
        if available < pick.qty:
            raise TrackingConflict(
                _("Batch %(batch)s of %(item)s: %(available)s at %(location)s, %(qty)s needed.")
                % {
                    "batch": pick.number,
                    "item": item_label(line.item),
                    "available": f"{available.normalize():f}",
                    "location": line.location.code,
                    "qty": f"{pick.qty.normalize():f}",
                },
                code="inventory.batch.insufficient",
            )
        self._check_expiry(line, batch)
        self._batches[batch.pk] = batch
        return batch

    def _check_expiry(self, line: Any, batch: Batch) -> None:
        """An expired batch issued (sale, assembly): warns or is refused by the organisation's
        setting (H-06-T07); transfers and adjustments go through."""
        if line.type not in (MovementType.ISSUE, MovementType.ASSEMBLY_ISSUE):
            return
        if batch.expiry_date is None or batch.expiry_date >= self.date:
            return
        from .fefo import expired_policy
        from .models import ExpiredPolicy

        values = {
            "batch": batch.number,
            "item": item_label(line.item),
            "date": batch.expiry_date.isoformat(),
        }
        if self._policy is None:
            self._policy = expired_policy(self.organisation)
        if self._policy == ExpiredPolicy.BLOCK:
            raise TrackingConflict(
                _(
                    "Batch %(batch)s of %(item)s expired on %(date)s: the organisation doesn't "
                    "issue expired batches. Choose another batch."
                )
                % values,
                code="inventory.batch.expired",
            )
        self.warnings.append(
            {
                "code": "inventory.batch.expired",
                "detail": _("Batch %(batch)s of %(item)s expired on %(date)s.") % values,
            }
        )

    def _load_serials(self, lines: Sequence[Any]) -> None:
        wanted: dict[int, set[str]] = defaultdict(set)
        for line in lines:
            if line.tracking is not None:
                for number in line.tracking.serials:
                    wanted[int(line.item.pk)].add(number)
            if line.reversal_of is not None:
                for number in reversed_tracking(line.reversal_of).serials:
                    wanted[int(line.item.pk)].add(number)
        for item_id, numbers in sorted(wanted.items()):
            for serial in self._serial_query(item_id, numbers):
                self._serials[(item_id, serial.number)] = serial

    def _serial_query(self, item_id: int, numbers: set[str]) -> list[SerialNumber]:
        """The serials, **locked** (H-06-T06): ``SELECT … FOR UPDATE`` in id order before they
        are checked, so two movements of one serial run one after the other — the second sees
        the first's result (issued, in stock elsewhere) and is refused: a serial is in one
        location only and is never issued twice. A new serial received twice at once is kept
        apart by the (organisation, item, number) unique index."""
        return list(
            SerialNumber._base_manager.filter(
                organisation_id=self.organisation.pk, item_id=item_id, number__in=sorted(numbers)
            )
            .select_related("location")
            .select_for_update(of=("self",))
            .order_by("pk")
        )

    def _serial(self, item: Any, number: str) -> SerialNumber | None:
        key = (int(item.pk), number)
        if key not in self._serials:
            found = self._serial_query(int(item.pk), {number})
            if found:
                self._serials[key] = found[0]
        return self._serials.get(key)

    def _plan_serials(
        self, index: int, plan: _Plan, line: Any, qty: Decimal, tracking: Tracking
    ) -> None:
        count = abs(qty)
        if count != count.to_integral_value():
            raise InventoryError(
                _("%(item)s is tracked by serial number: move whole units.")
                % {"item": item_label(line.item)},
                code="inventory.tracking.serial_whole",
            )
        numbers = list(tracking.serials)
        duplicates = sorted({n for n in numbers if numbers.count(n) > 1})
        if duplicates:
            raise _invalid(
                _("%(item)s: serial numbers entered twice: %(numbers)s")
                % {"item": item_label(line.item), "numbers": ", ".join(duplicates[:10])}
            )
        if len(numbers) != count:
            raise InventoryError(
                _("%(item)s: %(given)s serial numbers for a quantity of %(qty)s.")
                % {
                    "item": item_label(line.item),
                    "given": len(numbers),
                    "qty": f"{count.normalize():f}",
                },
                code="inventory.tracking.serial_count",
            )
        for number in numbers:
            serial = self._serial(line.item, number)
            if qty > 0:
                serial = self._serial_in(line, number, serial)
            else:
                serial = self._serial_out(line, number, serial)
            self._last[(int(line.item.pk), number)] = index
            plan.serials.append(serial)

    def _serial_in(self, line: Any, number: str, serial: SerialNumber | None) -> SerialNumber:
        if serial is None:
            serial = SerialNumber(organisation=self.organisation, item=line.item, number=number)
            self._serials[(int(line.item.pk), number)] = serial
        elif serial.status == SerialStatus.IN_STOCK:
            where = serial.location.code if serial.location is not None else "—"
            raise TrackingConflict(
                _("Serial %(serial)s of %(item)s is already in stock at %(location)s.")
                % {"serial": number, "item": item_label(line.item), "location": where},
                code="inventory.serial.in_stock",
            )
        serial.status = SerialStatus.IN_STOCK
        serial.location = line.location
        return serial

    def _serial_out(self, line: Any, number: str, serial: SerialNumber | None) -> SerialNumber:
        if serial is None or serial.status != SerialStatus.IN_STOCK:
            state = (
                _("isn't known")
                if serial is None
                else _("was already issued")
                if serial.status == SerialStatus.ISSUED
                else _("was scrapped")
            )
            raise TrackingConflict(
                _("Serial %(serial)s of %(item)s %(state)s: it can't go out again.")
                % {"serial": number, "item": item_label(line.item), "state": state},
                code="inventory.serial.not_in_stock",
            )
        if serial.location is None or serial.location.pk != line.location.pk:
            where = serial.location.code if serial.location is not None else "—"
            raise TrackingConflict(
                _("Serial %(serial)s of %(item)s is at %(where)s, not at %(location)s.")
                % {
                    "serial": number,
                    "item": item_label(line.item),
                    "where": where,
                    "location": line.location.code,
                },
                code="inventory.serial.other_location",
            )
        serial.status = (
            SerialStatus.SCRAPPED if line.type == MovementType.ADJUSTMENT else SerialStatus.ISSUED
        )
        serial.location = None
        return serial

    # ---- finish ------------------------------------------------------------------------------

    def finish(self, rows: Sequence[StockMovement]) -> None:
        for key, serial in self._serials.items():
            index = self._last.get(key)
            if index is None:
                continue
            serial.last_movement = rows[index]
            serial.save()
        batch_links: list[StockMovementBatch] = []
        serial_links: list[StockMovementSerial] = []
        for row, plan in zip(rows, self.plans, strict=True):
            if plan is None:
                continue
            batch_links += [
                StockMovementBatch(
                    organisation=self.organisation, movement=row, batch=batch, qty=qty
                )
                for batch, qty in plan.batches
            ]
            serial_links += [
                StockMovementSerial(organisation=self.organisation, movement=row, serial=serial)
                for serial in plan.serials
            ]
        StockMovementBatch._base_manager.bulk_create(batch_links)
        StockMovementSerial._base_manager.bulk_create(serial_links)
        self._apply_levels()
        if self._used:
            LineTracking._base_manager.filter(pk__in=self._used).delete()

    def _apply_levels(self) -> None:
        for (batch_id, location_id), delta in sorted(self._deltas.items()):
            if delta == 0:
                continue
            level = (
                BatchLevel._base_manager.select_for_update()
                .filter(batch_id=batch_id, location_id=location_id)
                .first()
            )
            if level is None:
                batch = self._batches[batch_id]
                level = BatchLevel(
                    organisation=self.organisation,
                    batch=batch,
                    item_id=batch.item_id,
                    location_id=location_id,
                    qty=ZERO,
                )
            level.qty = Decimal(level.qty) + delta
            if level.qty < 0:
                raise TrackingConflict(
                    _("Batch %(batch)s would go below zero at this location.")
                    % {"batch": self._batches[batch_id].number},
                    code="inventory.batch.insufficient",
                )
            level.save()


def reversed_tracking(movement: StockMovement) -> Tracking:
    """What ``movement`` moved, as the tracking of its reversal (same batches and serials)."""
    batches = tuple(
        BatchPick(number, abs(Decimal(qty)))
        for number, qty in StockMovementBatch._base_manager.filter(movement_id=movement.pk)
        .order_by("pk")
        .values_list("batch__number", "qty")
    )
    serials = tuple(
        StockMovementSerial._base_manager.filter(movement_id=movement.pk)
        .order_by("pk")
        .values_list("serial__number", flat=True)
    )
    return Tracking(batches, serials)


def session(organisation: Any, date: dt.date, source_type: str) -> TrackingSession:
    return TrackingSession(organisation, date, source_type)
