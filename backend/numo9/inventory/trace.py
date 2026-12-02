"""Traceability of batches and serial numbers (H-06-T08).

``batch_trace(batch, today)`` — **where a batch came from and where it went**: the batch (dates,
expiry state), its quantity per location, and every movement that moved it, in date order, each
with its document (label and link, ``sources.describe``) and the contact of that document
(supplier of a goods receipt or bill, customer of an invoice or credit note):

- ``backward`` — what brought it in: receipts (goods receipts, bills, assembly receipts,
  positive adjustments such as opening stock) and their reversals, with ``suppliers`` summed;
- ``forward`` — what took it out or brought it back from outside: sales and their returns,
  negative adjustments, assembly issues and transfers (one row per transfer, from → to), with
  ``customers`` summed (net of returns) — the recall list.

``serial_trace(serial, today)`` — the same for a serial number: its status and location, the
``chain`` of every movement in date order (a sale, a return, a re-sale…), ``origin`` (the first
receipt with its supplier) and ``backward`` / ``forward`` as above.

Reversed movements and reversals are listed (flagged); the sums net them out.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from collections.abc import Callable, Iterable
from decimal import Decimal
from typing import Any

from . import sources
from .models import (
    Batch,
    MovementType,
    SerialNumber,
    StockMovement,
    StockMovementBatch,
    StockMovementSerial,
)

ZERO = Decimal(0)
#: Movement types that bring goods in from outside (the backward side).
ORIGIN_TYPES = frozenset({MovementType.RECEIPT, MovementType.ASSEMBLY_RECEIPT})
TRANSFERS = frozenset({MovementType.TRANSFER_OUT, MovementType.TRANSFER_IN})

ContactResolver = Callable[[list[str]], dict[str, Any]]


def _receipt_contacts(ids: list[str]) -> dict[str, Any]:
    from numo9.purchases.models import GoodsReceipt

    return {
        str(r.public_id): r.purchase_order.contact
        for r in GoodsReceipt._base_manager.filter(public_id__in=ids).select_related(
            "purchase_order__contact"
        )
    }


def _document_contacts(model_path: str) -> ContactResolver:
    def resolve(ids: list[str]) -> dict[str, Any]:
        from django.apps import apps

        model = apps.get_model(model_path)
        return {
            str(d.public_id): d.contact
            for d in model._base_manager.filter(public_id__in=ids).select_related("contact")
        }

    return resolve


def _revision_contacts(ids: list[str]) -> dict[str, Any]:
    from numo9.sales.models import InvoiceRevision

    return {
        str(r.public_id): r.invoice.contact
        for r in InvoiceRevision._base_manager.filter(public_id__in=ids).select_related(
            "invoice__contact"
        )
    }


#: The contact of a movement's source document, per source type.
CONTACTS: dict[str, ContactResolver] = {
    sources.GOODS_RECEIPT: _receipt_contacts,
    sources.BILL: _document_contacts("purchases.Bill"),
    sources.INVOICE_REVISION: _revision_contacts,
    sources.CREDIT_NOTE: _document_contacts("sales.CreditNote"),
}


def contacts_of(movements: Iterable[StockMovement]) -> dict[tuple[str, str], dict[str, str]]:
    """``{(source_type, source_id): {"id", "name"}}`` for the movements' documents that have a
    contact (one query per source type)."""
    wanted: dict[str, set[str]] = defaultdict(set)
    for movement in movements:
        if movement.source_type in CONTACTS and movement.source_id:
            wanted[movement.source_type].add(movement.source_id)
    found: dict[tuple[str, str], dict[str, str]] = {}
    for source_type, ids in wanted.items():
        try:
            contacts = CONTACTS[source_type](sorted(ids))
        except (ValueError, LookupError):  # a source id that isn't a uuid
            contacts = {}
        for source_id, contact in contacts.items():
            if contact is not None:
                found[(source_type, source_id)] = {
                    "id": str(contact.public_id),
                    "name": contact.display_name,
                }
    return found


def _qty(value: Decimal) -> str:
    return f"{Decimal(value).normalize():f}"


def _location(location: Any) -> dict[str, str] | None:
    if location is None:
        return None
    return {"id": str(location.public_id), "code": location.code, "name": location.name}


def _origin(movement: StockMovement) -> StockMovement:
    original = movement.reversal_of
    return original if original is not None else movement


def _is_backward(movement: StockMovement) -> bool:
    original = _origin(movement)
    if original.type in ORIGIN_TYPES:
        return True
    return original.type == MovementType.ADJUSTMENT and Decimal(original.base_qty) > 0


def _entries(links: list[tuple[StockMovement, Decimal]], organisation: Any) -> list[dict[str, Any]]:
    """One row per movement (a transfer's two legs are one row, from → to), in date order."""
    movements = [m for m, _q in links]
    described = sources.describe(movements, organisation)
    contacts = contacts_of(movements)
    reversed_ids = set(
        StockMovement._base_manager.filter(
            reversal_of_id__in=[m.pk for m in movements]
        ).values_list("reversal_of_id", flat=True)
    )
    ins = {
        (m.source_type, m.source_id, m.source_line_id, m.reversal_of_id is not None): m
        for m in movements
        if m.type == MovementType.TRANSFER_IN
    }
    rows: list[dict[str, Any]] = []
    for movement, qty in links:
        if movement.type == MovementType.TRANSFER_IN:
            continue
        key = (movement.source_type, movement.source_id)
        row: dict[str, Any] = {
            "movement": str(movement.public_id),
            "date": movement.date.isoformat(),
            "type": movement.type,
            "qty": _qty(qty),
            "location": _location(movement.location),
            "to_location": None,
            "source": described.get(key),
            "contact": contacts.get(key),
            "is_reversal": movement.reversal_of_id is not None,
            "reversed": movement.pk in reversed_ids,
            "direction": "backward" if _is_backward(movement) else "forward",
        }
        if movement.type == MovementType.TRANSFER_OUT:
            pair = ins.get(
                (
                    movement.source_type,
                    movement.source_id,
                    movement.source_line_id,
                    movement.reversal_of_id is not None,
                )
            )
            row["to_location"] = _location(pair.location) if pair is not None else None
            row["qty"] = _qty(abs(qty))
        rows.append(row)
    return rows


def _sum_contacts(rows: list[dict[str, Any]], sign: int) -> list[dict[str, Any]]:
    totals: dict[str, Decimal] = defaultdict(Decimal)
    names: dict[str, str] = {}
    for row in rows:
        contact = row["contact"]
        if contact is None or row["type"] in TRANSFERS:
            continue
        totals[contact["id"]] += sign * Decimal(row["qty"])
        names[contact["id"]] = contact["name"]
    return [
        {"id": cid, "name": names[cid], "qty": _qty(total)}
        for cid, total in sorted(totals.items(), key=lambda kv: names[kv[0]])
        if total != 0
    ]


def _sides(rows: list[dict[str, Any]]) -> dict[str, Any]:
    backward = [r for r in rows if r["direction"] == "backward"]
    forward = [r for r in rows if r["direction"] == "forward"]
    return {
        "backward": backward,
        "forward": forward,
        "suppliers": _sum_contacts(backward, 1),
        "customers": _sum_contacts(forward, -1),
    }


def _item(item: Any) -> dict[str, Any]:
    from .api import item_ref

    return {**item_ref(item), "tracking_mode": item.tracking_mode}


def batch_body(batch: Batch, today: dt.date) -> dict[str, Any]:
    held = [
        level
        for level in batch.levels.select_related("location").order_by("location__code")
        if Decimal(level.qty) > 0
    ]
    levels = [{"location": _location(lv.location), "qty": _qty(lv.qty)} for lv in held]
    return {
        "id": str(batch.public_id),
        "number": batch.number,
        "item": _item(batch.item),
        "mfg_date": batch.mfg_date.isoformat() if batch.mfg_date else None,
        "expiry_date": batch.expiry_date.isoformat() if batch.expiry_date else None,
        "expiry_state": batch.expiry_state(today),
        "on_hand": _qty(sum((Decimal(lv.qty) for lv in held), ZERO)),
        "levels": levels,
    }


def serial_body(serial: SerialNumber) -> dict[str, Any]:
    return {
        "id": str(serial.public_id),
        "number": serial.number,
        "item": _item(serial.item),
        "status": serial.status,
        "location": _location(serial.location),
    }


def batch_trace(batch: Batch, today: dt.date) -> dict[str, Any]:
    """See the module docstring."""
    links = [
        (link.movement, Decimal(link.qty))
        for link in StockMovementBatch._base_manager.filter(batch_id=batch.pk)
        .select_related("movement__location", "movement__reversal_of")
        .order_by("movement__date", "movement_id")
    ]
    rows = _entries(links, batch.organisation)
    received = sum((Decimal(r["qty"]) for r in rows if r["direction"] == "backward"), ZERO)
    return {
        "kind": "batch",
        "batch": batch_body(batch, today),
        "received": _qty(received),
        "chain": rows,
        **_sides(rows),
    }


def serial_trace(serial: SerialNumber) -> dict[str, Any]:
    """See the module docstring."""
    links = [
        (link.movement, Decimal(1) if Decimal(link.movement.base_qty) > 0 else Decimal(-1))
        for link in StockMovementSerial._base_manager.filter(serial_id=serial.pk)
        .select_related("movement__location", "movement__reversal_of")
        .order_by("movement__date", "movement_id")
    ]
    rows = _entries(links, serial.organisation)
    origin = next(
        (
            r
            for r in rows
            if r["direction"] == "backward" and not r["is_reversal"] and not r["reversed"]
        ),
        None,
    )
    return {
        "kind": "serial",
        "serial": serial_body(serial),
        "origin": origin,
        "chain": rows,
        **_sides(rows),
    }
