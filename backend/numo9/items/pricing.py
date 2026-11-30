"""Price resolution (H-01-T07): the price of an item on a document line.

``resolve_price(item, contact=…, on=…, qty=…, currency=…)`` walks the precedence of the H-01
card and returns the first step that has a price for the line:

1. **customer** — the customer's own price (``CustomerItemPrice``);
2. **contact_list** — the price list assigned to the customer (``ContactPriceList``);
3. **default_list** — the organisation's default price list;
4. **base** — the item's base sale price.

Inside a step, a price applies when it is valid on the document date (``valid_from`` …
``valid_to``, both inclusive, open ends allowed) and its minimum quantity is at most the line's
quantity; the **largest** such minimum wins (quantity breaks: 1 → 10 → 50). A step whose prices
are all for larger quantities, or out of date, or in another currency than the document's,
passes to the next step. The base price is in the organisation's base currency (CAD); until R-01
converts between currencies, a document in another currency only gets prices stated in that
currency (the base price is then not offered: ``source = "none"``).

The result carries a ``source`` code and a plain-language ``label`` ("Wholesale price list, from
10") shown on the line, so the user can see why a price was picked. ``pick`` is the pure part of
the rule (no database), checked by a Hypothesis property test.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.utils import timezone
from django.utils.translation import gettext as _

#: The precedence, first step first.
SOURCES: tuple[str, ...] = ("customer", "contact_list", "default_list", "base")
NONE = "none"


@dataclass(frozen=True)
class Candidate:
    """One price a step could use."""

    price: Decimal
    currency: str
    min_qty: Decimal = Decimal("1")
    valid_from: dt.date | None = None
    valid_to: dt.date | None = None
    tax_inclusive: bool = False
    #: The record's public id (hex) and, for list prices, the list's — for the UI link.
    record: str = ""
    price_list: str = ""
    price_list_name: str = ""

    def valid_on(self, day: dt.date) -> bool:
        return (self.valid_from is None or self.valid_from <= day) and (
            self.valid_to is None or day <= self.valid_to
        )


@dataclass(frozen=True)
class ResolvedPrice:
    """The price of a line and where it came from."""

    price: Decimal | None
    currency: str
    source: str
    label: str
    tax_inclusive: bool = False
    min_qty: Decimal | None = None
    record: str = ""
    price_list: str = ""
    price_list_name: str = ""
    #: The steps tried before the winning one, with why each passed (for the "why?" popover).
    skipped: tuple[str, ...] = field(default=())

    def as_dict(self) -> dict[str, Any]:
        return {
            "price": None if self.price is None else f"{self.price:f}",
            "currency": self.currency,
            "source": self.source,
            "label": self.label,
            "tax_inclusive": self.tax_inclusive,
            "min_qty": None if self.min_qty is None else f"{self.min_qty.normalize():f}",
            "record": self.record,
            "price_list": self.price_list,
            "price_list_name": self.price_list_name,
            "skipped": list(self.skipped),
        }


def best_in_step(
    candidates: Iterable[Candidate], *, on: dt.date, qty: Decimal, currency: str | None
) -> Candidate | None:
    """The price of one step for the line: valid on ``on``, in ``currency`` (any when None),
    minimum quantity at most ``qty`` — the largest such minimum (ties: the latest start)."""
    usable = [
        c
        for c in candidates
        if c.valid_on(on) and c.min_qty <= qty and (currency is None or c.currency == currency)
    ]
    if not usable:
        return None
    return max(usable, key=lambda c: (c.min_qty, c.valid_from or dt.date.min))


def pick(
    steps: Sequence[tuple[str, Sequence[Candidate]]],
    *,
    on: dt.date,
    qty: Decimal,
    currency: str | None,
) -> tuple[str, Candidate | None, tuple[str, ...]]:
    """The first step (in the given order) with a usable price: ``(source, candidate, skipped)``;
    ``("none", None, …)`` when no step has one."""
    skipped: list[str] = []
    for source, candidates in steps:
        chosen = best_in_step(candidates, on=on, qty=qty, currency=currency)
        if chosen is not None:
            return source, chosen, tuple(skipped)
        skipped.append(source)
    return NONE, None, tuple(skipped)


def _qty_label(qty: Decimal) -> str:
    return f"{qty.normalize():f}"


def _label(source: str, chosen: Candidate | None) -> str:
    if chosen is None:
        return _("No price set: enter one on the line, or give the item a base price.")
    breaks = (
        _(", from %(qty)s") % {"qty": _qty_label(chosen.min_qty)}
        if chosen.min_qty > Decimal("1")
        else ""
    )
    if source == "customer":
        return _("Customer price") + breaks
    if source in ("contact_list", "default_list"):
        text = _("%(list)s price list") % {"list": chosen.price_list_name}
        if source == "default_list":
            text += _(" (default)")
        return text + breaks
    return _("Base price")


def _effective(entries: Any, **extra: Any) -> list[Candidate]:
    return [
        Candidate(
            price=e.price,
            min_qty=e.min_qty,
            valid_from=e.valid_from,
            valid_to=e.valid_to,
            record=e.public_id.hex,
            **{k: (v(e) if callable(v) else v) for k, v in extra.items()},
        )
        for e in entries
    ]


def _list_candidates(price_list: Any, item: Any) -> list[Candidate]:
    from .models import PriceListItem

    entries = PriceListItem._base_manager.filter(
        price_list_id=price_list.pk, item_id=item.pk, deleted_at__isnull=True
    )
    return _effective(
        entries,
        currency=price_list.currency,
        tax_inclusive=price_list.tax_inclusive,
        price_list=price_list.public_id.hex,
        price_list_name=price_list.name,
    )


def resolve_price(
    item: Any,
    *,
    contact: Any = None,
    on: dt.date | None = None,
    qty: Decimal | int | str = Decimal("1"),
    currency: str | None = None,
) -> ResolvedPrice:
    """Resolve the sale price of ``item`` for a line (see the module docstring)."""
    from numo9.orgsettings.models import BASE_CURRENCY

    from .models import ContactPriceList, CustomerItemPrice, PriceList

    on = on or timezone.localdate()
    quantity = Decimal(str(qty)) if not isinstance(qty, Decimal) else qty
    if quantity <= 0:
        quantity = Decimal("1")
    currency = (currency or "").strip().upper() or None
    org_id = item.organisation_id

    customer: list[Candidate] = []
    contact_list: list[Candidate] = []
    assigned = None
    if contact is not None:
        customer = _effective(
            CustomerItemPrice._base_manager.filter(
                contact_id=contact.pk, item_id=item.pk, deleted_at__isnull=True
            ),
            currency=lambda e: e.currency,
        )
        assignment = (
            ContactPriceList._base_manager.filter(contact_id=contact.pk, deleted_at__isnull=True)
            .select_related("price_list")
            .first()
        )
        if assignment is not None and assignment.price_list.deleted_at is None:
            assigned = assignment.price_list
            contact_list = _list_candidates(assigned, item)
    default = PriceList._base_manager.filter(
        organisation_id=org_id, is_default=True, deleted_at__isnull=True
    ).first()
    default_list = (
        _list_candidates(default, item)
        if default is not None and (assigned is None or default.pk != assigned.pk)
        else []
    )
    base = (
        [Candidate(price=item.sales_price, currency=BASE_CURRENCY)]
        if item.sales_price is not None
        else []
    )
    source, chosen, skipped = pick(
        (
            ("customer", customer),
            ("contact_list", contact_list),
            ("default_list", default_list),
            ("base", base),
        ),
        on=on,
        qty=quantity,
        currency=currency,
    )
    return ResolvedPrice(
        price=None if chosen is None else chosen.price,
        currency=chosen.currency if chosen is not None else (currency or BASE_CURRENCY),
        source=source,
        label=_label(source, chosen),
        tax_inclusive=bool(chosen and chosen.tax_inclusive),
        min_qty=None if chosen is None or source == "base" else chosen.min_qty,
        record=chosen.record if chosen is not None else "",
        price_list=chosen.price_list if chosen is not None else "",
        price_list_name=chosen.price_list_name if chosen is not None else "",
        skipped=skipped,
    )
