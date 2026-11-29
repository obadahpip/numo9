"""Aging bucket engine (K-03-T02): open items (K-03-T01) sorted into age buckets.

**Buckets** are configurable: ``buckets_from(edges)`` builds them from the last day of each
bucket past the first — the default ``(30, 60, 90)`` gives **Current**, **1–30**, **31–60**,
**61–90** and **Over 90** days; ``(15, 30)`` gives Current, 1–15, 16–30, Over 30. Edges must be
whole days, strictly increasing and positive (``reports.aging.edges``). ``parse_edges("30,60,90")``
reads the report parameter.

**Basis** (``BASES``):

- ``due_date`` — days **past due** at the as-at date: ``as_at − due date``; zero or less (not yet
  due) is Current. A document without a due date (a credit note, a prepayment) is Current — the
  rule of the contact statements' aging (B-02), so a statement and the aging report agree;
- ``invoice_date`` — days since the **document date**: ``as_at − date``; a document dated on the
  as-at date is Current.

``age(items, as_at, basis, buckets)`` → ``Aging``: each item with its days and bucket
(``AgedItem``), per contact the amount and count in every bucket and the total, and the grand
totals; the total of every row (and of the report) is the sum of its open items — the buckets only
split it. Credits stay negative in their bucket.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from .engine import ReportError
from .open_items import ZERO, OpenDocument

BASES = ("due_date", "invoice_date")
DEFAULT_EDGES: tuple[int, ...] = (30, 60, 90)
MAX_BUCKETS = 12


@dataclass(frozen=True)
class Bucket:
    key: str  # "current", "1_30", "over_90"
    low: int | None  # first day in the bucket (None: no lower end — Current)
    high: int | None  # last day (None: no upper end)

    @property
    def label(self) -> str:
        if self.low is None:
            return _("Current")
        if self.high is None:
            return _("Over %(days)s days") % {"days": self.low - 1}
        return _("%(low)s–%(high)s days") % {"low": self.low, "high": self.high}

    def holds(self, days: int) -> bool:
        if self.low is None:
            return self.high is None or days <= self.high
        return days >= self.low and (self.high is None or days <= self.high)


def buckets_from(edges: Sequence[int] = DEFAULT_EDGES) -> tuple[Bucket, ...]:
    """Current, then one bucket per edge (``1–30`` …), then ``Over <last edge>`` (docstring)."""
    values = list(edges)
    if (
        not values
        or len(values) > MAX_BUCKETS
        or any(not isinstance(v, int) or isinstance(v, bool) or v < 1 for v in values)
        or any(b <= a for a, b in zip(values, values[1:], strict=False))
    ):
        raise ReportError(
            _("Aging buckets are whole days, increasing, e.g. 30, 60, 90."),
            code="reports.aging.edges",
        )
    out = [Bucket("current", None, 0)]
    low = 1
    for edge in values:
        out.append(Bucket(f"{low}_{edge}", low, edge))
        low = edge + 1
    out.append(Bucket(f"over_{values[-1]}", low, None))
    return tuple(out)


def parse_edges(text: str | None) -> tuple[int, ...]:
    """``"30, 60, 90"`` → ``(30, 60, 90)``; empty → the default; anything else is refused."""
    if text is None or not str(text).strip():
        return DEFAULT_EDGES
    try:
        values = tuple(int(part) for part in str(text).replace(";", ",").split(","))
    except ValueError:
        raise ReportError(
            _("Aging buckets are whole days, increasing, e.g. 30, 60, 90."),
            code="reports.aging.edges",
        ) from None
    buckets_from(values)  # checks them
    return values


def days_of(item: OpenDocument, as_at: dt.date, basis: str) -> int:
    """The item's age in days on the basis (module docstring)."""
    if basis == "invoice_date":
        return (as_at - item.date).days
    if basis != "due_date":
        raise ReportError(_("Age by due date or invoice date."), code="reports.aging.basis")
    return (as_at - item.due_date).days if item.due_date else 0


def bucket_of(days: int, buckets: Sequence[Bucket]) -> Bucket:
    for bucket in buckets:
        if bucket.holds(days):
            return bucket
    return buckets[0]  # pragma: no cover — the buckets cover every day by construction


@dataclass(frozen=True)
class AgedItem:
    item: OpenDocument
    days: int
    bucket: str


@dataclass
class AgingRow:
    contact_id: int
    amounts: dict[str, Decimal]
    counts: dict[str, int]
    items: list[AgedItem] = field(default_factory=list)

    @property
    def total(self) -> Decimal:
        return sum(self.amounts.values(), ZERO)


@dataclass
class Aging:
    as_at: dt.date
    basis: str
    buckets: tuple[Bucket, ...]
    rows: dict[int, AgingRow]

    def totals(self) -> dict[str, Decimal]:
        out = {b.key: ZERO for b in self.buckets}
        for row in self.rows.values():
            for key, amount in row.amounts.items():
                out[key] += amount
        return out

    def counts(self) -> dict[str, int]:
        out = {b.key: 0 for b in self.buckets}
        for row in self.rows.values():
            for key, n in row.counts.items():
                out[key] += n
        return out

    @property
    def total(self) -> Decimal:
        return sum(self.totals().values(), ZERO)


def age(
    items: Iterable[OpenDocument],
    as_at: dt.date,
    basis: str = "due_date",
    buckets: Sequence[Bucket] | None = None,
) -> Aging:
    """Sort ``items`` into the buckets, per contact (module docstring)."""
    if basis not in BASES:
        raise ReportError(_("Age by due date or invoice date."), code="reports.aging.basis")
    chosen = tuple(buckets or buckets_from())
    rows: dict[int, AgingRow] = {}
    for item in items:
        days = days_of(item, as_at, basis)
        bucket = bucket_of(days, chosen)
        row = rows.get(item.contact_id)
        if row is None:
            row = AgingRow(
                item.contact_id, {b.key: ZERO for b in chosen}, {b.key: 0 for b in chosen}
            )
            rows[item.contact_id] = row
        row.amounts[bucket.key] += item.outstanding
        row.counts[bucket.key] += 1
        row.items.append(AgedItem(item, days, bucket.key))
    return Aging(as_at, basis, chosen, rows)


def age_side(
    organisation: Any,
    side: Any,
    as_at: dt.date,
    *,
    basis: str = "due_date",
    edges: Sequence[int] = DEFAULT_EDGES,
    contacts: Iterable[int] | None = None,
) -> Aging:
    """The open items of the side as at the date (K-03-T01), aged."""
    from .open_items import open_items

    return age(open_items(organisation, side, as_at, contacts), as_at, basis, buckets_from(edges))


def org_aging(organisation: Any) -> tuple[tuple[int, ...], str]:
    """The organisation's aging buckets (edges) and basis (K-03-T06 ``AgingSettings``), or the
    defaults — what a report run that names none uses."""
    from .models import AgingSettings

    found = AgingSettings._base_manager.filter(organisation=organisation).first()
    if found is None:
        return DEFAULT_EDGES, "due_date"
    try:
        edges = tuple(int(v) for v in found.buckets)
        buckets_from(edges)
    except (TypeError, ValueError, ReportError):
        edges = DEFAULT_EDGES
    return edges, found.basis if found.basis in BASES else "due_date"
