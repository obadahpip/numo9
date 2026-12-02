"""Accounting-book amortization calculators (I-01-T09) — pure functions, no database.

The schedule preview (``numo9.assets.schedule``) and I-02's depreciation runs share these, so a
preview and a posted run can never disagree. Everything is ``Decimal``, rounded half-up to the
cent once per period; nothing here reads a model — callers build a ``BookSettings``
(``BookSettings.of(asset)`` for a ``FixedAsset``, saved or not).

Months. Amortization is counted in whole months. The **first month** depends on the convention:

- full month — the in-service month counts in full (in service 20 Jul → July is the first month);
- half month — an asset put in service on the 1st…15th counts from that month, after the 15th
  from the next month (in service 20 Jul → August).

A month belongs to the period that contains its first day; periods (``Period``: first and last
day, inclusive) are normally whole months — a month end, a fiscal year.

Methods (``charge(settings, period, accumulated_before)``):

- **straight-line** (``sl``) — the amount still to amortize (cost − residual − accumulated so
  far) spread evenly over the months of useful life still left: ``remaining × months in period /
  months of life left``. When the life ends inside the period the whole remainder is charged, so
  rounding differences are absorbed in the last period and the total is exactly cost − residual.
  Working from what is left (rather than cost ÷ life) makes it prospective: opening accumulated
  amortization brought in at conversion, or a change of life, spreads over the rest of the life
  without a catch-up.
- **declining balance** (``db``) — the period's opening net book value × annual rate × the
  period's fraction of a year (months ÷ 12), charged on the opening value (no compounding inside
  the period).

Both never take the net book value below the residual value and never charge a negative amount.
``schedule(settings, periods, accumulated_before)`` chains periods: each one's closing
accumulated amortization is the next one's opening.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
MONTHS_A_YEAR = 12
#: An asset put in service after this day of the month starts the next month (half month).
HALF_MONTH_LAST_DAY = 15

Method = Literal["sl", "db"]
ConventionName = Literal["full_month", "half_month"]


class IncompleteSettings(ValueError):
    """The asset's book settings can't be calculated yet; ``fields`` names what is missing."""

    def __init__(self, fields: Iterable[str]) -> None:
        self.fields: tuple[str, ...] = tuple(fields)
        super().__init__(", ".join(self.fields))


@dataclass(frozen=True)
class Period:
    """A period of the books: ``start`` and ``end`` both included."""

    start: dt.date
    end: dt.date

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise ValueError(f"period ends before it starts: {self.start} … {self.end}")

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1


@dataclass(frozen=True)
class BookSettings:
    """What the accounting book needs to amortize one asset."""

    cost: Decimal
    residual: Decimal
    method: Method
    in_service_date: dt.date
    rate: Decimal | None = None
    life_months: int | None = None
    convention: ConventionName = "full_month"

    def __post_init__(self) -> None:
        missing = []
        if self.method == "sl" and not self.life_months:
            missing.append("useful_life_months")
        if self.method == "db" and not self.rate:
            missing.append("book_rate")
        if missing:
            raise IncompleteSettings(missing)

    @property
    def depreciable(self) -> Decimal:
        """Cost less residual value: what the book amortizes over the asset's life."""
        return max(Decimal(self.cost) - Decimal(self.residual), ZERO)

    @classmethod
    def of(cls, asset: Any) -> BookSettings:
        """The settings of a ``FixedAsset`` (or anything with its field names); raises
        ``IncompleteSettings`` naming the fields still missing."""
        missing = [
            name
            for name, value in (
                ("cost", asset.cost),
                ("in_service_date", asset.in_service_date),
            )
            if not value
        ]
        if asset.book_method == "sl" and not asset.useful_life_months:
            missing.append("useful_life_months")
        if asset.book_method == "db" and not asset.book_rate:
            missing.append("book_rate")
        if asset.book_method not in ("sl", "db"):
            missing.append("book_method")
        if missing:
            raise IncompleteSettings(missing)
        return cls(
            cost=Decimal(asset.cost),
            residual=Decimal(asset.residual_value or 0),
            method=asset.book_method,
            in_service_date=asset.in_service_date,
            rate=Decimal(asset.book_rate) if asset.book_rate is not None else None,
            life_months=int(asset.useful_life_months) if asset.useful_life_months else None,
            convention=asset.convention or "full_month",
        )


@dataclass(frozen=True)
class BookCharge:
    """One period of an asset's book amortization."""

    period: Period
    months: int
    opening_nbv: Decimal
    charge: Decimal
    closing_nbv: Decimal
    accumulated: Decimal


def cents(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def first_month(in_service_date: dt.date, convention: ConventionName = "full_month") -> dt.date:
    """The first day of the first month amortized (module docstring)."""
    month = in_service_date.replace(day=1)
    if convention == "half_month" and in_service_date.day > HALF_MONTH_LAST_DAY:
        return add_months(month, 1)
    return month


def add_months(day: dt.date, months: int) -> dt.date:
    """The first day of the month ``months`` after ``day``'s month."""
    index = day.year * MONTHS_A_YEAR + (day.month - 1) + months
    return dt.date(index // MONTHS_A_YEAR, index % MONTHS_A_YEAR + 1, 1)


def _month_index(day: dt.date) -> int:
    return day.year * MONTHS_A_YEAR + day.month - 1


def months_before(start: dt.date, first: dt.date) -> int:
    """How many amortized months (from ``first``) begin before ``start``."""
    begins = _month_index(start) + (0 if start.day == 1 else 1)
    return max(begins - _month_index(first), 0)


def months_in(period: Period, first: dt.date) -> int:
    """How many amortized months (from ``first``) begin inside ``period``."""
    after_end = months_before(period.end + dt.timedelta(days=1), first)
    return max(after_end - months_before(period.start, first), 0)


def straight_line_charge(
    settings: BookSettings, period: Period, accumulated_before: Decimal = ZERO
) -> Decimal:
    """The straight-line charge of ``period`` (module docstring)."""
    assert settings.life_months is not None  # noqa: S101 — BookSettings checks it
    remaining = settings.depreciable - Decimal(accumulated_before)
    first = first_month(settings.in_service_date, settings.convention)
    months = months_in(period, first)
    if remaining <= 0 or months == 0:
        return ZERO
    life_left = settings.life_months - months_before(period.start, first)
    if life_left <= months:
        return cents(remaining)
    return min(cents(remaining * months / life_left), cents(remaining))


def declining_balance_charge(
    settings: BookSettings, period: Period, accumulated_before: Decimal = ZERO
) -> Decimal:
    """The declining-balance charge of ``period`` (module docstring)."""
    assert settings.rate is not None  # noqa: S101 — BookSettings checks it
    opening = Decimal(settings.cost) - Decimal(accumulated_before)
    headroom = opening - Decimal(settings.residual)
    months = months_in(period, first_month(settings.in_service_date, settings.convention))
    if headroom <= 0 or months == 0:
        return ZERO
    charge = cents(opening * Decimal(settings.rate) / 100 * months / MONTHS_A_YEAR)
    return min(charge, cents(headroom))


def charge(settings: BookSettings, period: Period, accumulated_before: Decimal = ZERO) -> Decimal:
    """The book charge of ``period`` with the asset's method."""
    if settings.method == "sl":
        return straight_line_charge(settings, period, accumulated_before)
    return declining_balance_charge(settings, period, accumulated_before)


def schedule(
    settings: BookSettings, periods: Iterable[Period], accumulated_before: Decimal = ZERO
) -> list[BookCharge]:
    """The book amortization of consecutive ``periods``, starting with ``accumulated_before``
    already amortized (opening accumulated amortization)."""
    accumulated = Decimal(accumulated_before)
    first = first_month(settings.in_service_date, settings.convention)
    rows = []
    for period in periods:
        opening_nbv = Decimal(settings.cost) - accumulated
        amount = charge(settings, period, accumulated)
        accumulated += amount
        rows.append(
            BookCharge(
                period=period,
                months=months_in(period, first),
                opening_nbv=cents(opening_nbv),
                charge=amount,
                closing_nbv=cents(opening_nbv - amount),
                accumulated=cents(accumulated),
            )
        )
    return rows
