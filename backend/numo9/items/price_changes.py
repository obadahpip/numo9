"""Bulk price change of a price list (H-01-T19): every price of the list (or of some items)
raised or lowered by a percentage — previewed first, applied in one audited batch.

``change_prices(price_list, percent, items=None, apply=False)`` returns one row per price with
the old and new price; new prices are rounded to the cent (half up) and never below zero. Only
prices still in force or starting later change: a price whose validity ended stays as history.
Applying saves each price (its audit event keeps old and new) inside one audit batch, "Price list
changed by +5 %", in one transaction.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from numo9.audit.batch import audit_batch

from .models import PriceList, PriceListItem

CENT = Decimal("0.01")
FOUR = Decimal("0.0001")
#: Largest change asked in one go, either way (a typo of 500 for 5 is refused).
MAX_PERCENT = Decimal("100")


@dataclass(frozen=True)
class PriceChange:
    entry: PriceListItem
    old_price: Decimal
    new_price: Decimal

    def as_dict(self) -> dict[str, Any]:
        item = self.entry.item
        return {
            "id": str(self.entry.public_id),
            "item": {"id": str(item.public_id), "code": item.code, "name": item.name},
            "min_qty": f"{self.entry.min_qty.normalize():f}",
            "old_price": f"{self.old_price:.4f}",
            "new_price": f"{self.new_price:.4f}",
        }


def new_price(old: Decimal, percent: Decimal) -> Decimal:
    raised = old * (Decimal(100) + percent) / Decimal(100)
    # Rounded to the cent, stored with the field's four places (the audit diff reads 108.0000).
    return max(Decimal(0), raised.quantize(CENT, rounding=ROUND_HALF_UP)).quantize(FOUR)


def _entries(price_list: PriceList, items: list[str] | None, today: dt.date) -> Any:
    entries = (
        PriceListItem.objects.filter(price_list=price_list, deleted_at__isnull=True)
        .filter(Q(valid_to__isnull=True) | Q(valid_to__gte=today))
        .select_related("item")
        .order_by("item__code", "min_qty", "valid_from")
    )
    if items:
        entries = entries.filter(item__public_id__in=items)
    return entries


def change_prices(
    price_list: PriceList,
    percent: Decimal,
    *,
    items: list[str] | None = None,
    apply: bool = False,
) -> list[PriceChange]:
    today = timezone.localdate()
    changes = [
        PriceChange(entry, entry.price, new_price(entry.price, percent))
        for entry in _entries(price_list, items, today)
    ]
    if not apply:
        return changes
    sign = "+" if percent >= 0 else ""
    with (
        transaction.atomic(),
        audit_batch(
            f"Price list {price_list.name} changed by {sign}{percent.normalize():f} %",
            meta={"price_list": str(price_list.public_id), "percent": f"{percent}"},
        ),
    ):
        for change in changes:
            if change.new_price != change.old_price:
                change.entry.price = change.new_price
                change.entry.save()
    return changes
