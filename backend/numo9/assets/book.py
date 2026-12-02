"""Accounting-book amortization calculators (I-01-T09) — pure functions, no database.

The schedule preview (``numo9.assets.schedule``) and I-02's depreciation runs share these, so a
preview and a posted run can never disagree. Everything is ``Decimal``, rounded half-up to the
cent once per period; nothing here reads a model — callers build a ``BookSettings``
(``BookSettings.of(asset)`` for a ``FixedAsset``, saved or not).

Months. Amortization is counted in whole months. The **first month** depends on the convention:

- full month — the in-service month counts in full (in service 20 Jul → July is the first month);
- half month — an asset put in service on the 1st…15th counts from that month, after the 15th
  from the next month (in service 20 Jul → August).

The **last month** mirrors it when the asset leaves service (``BookSettings.disposal_date``, set by
I-05's disposals; I-02-T02): full month — the disposal month counts in full (disposed 10 Mar →
March is the last month); half month — disposed on the 1st…15th the disposal month isn't
amortized, after the 15th it is. Months after the last one are never charged.

A month belongs to the period that contains its first day; periods (``Period``: first and last
day, inclusive) are normally whole months — a month end, a fiscal year.

Methods (``charge(settings, period, accumulated_before)``):

- **straight-line** (``sl``, I-02-T02) — cost − residual over the useful life. While the asset
  is *on its straight-line path* (the accumulated amortization so far is exactly the straight-line
  amount of the months elapsed, ``(cost − residual) × months elapsed / life`` to the cent) the
  charge is the **cumulative** difference ``straight(months elapsed + months in period) −
  accumulated so far``: each period's rounding is absorbed by the next one, so twelve monthly runs
  equal one annual period to the cent and any split of the life adds up to the same amounts.
  Off the path — opening accumulated amortization brought in at conversion, a change of life or
  method (prospective only) — the amount still to amortize is spread evenly over the months of
  life left: ``remaining × months in period / months of life left``. Either way, when the life
  ends inside the period the whole remainder is charged, so rounding differences are absorbed in
  the last period and the total is exactly cost − residual.
- **declining balance** (``db``, I-02-T03) — opening net book value × annual rate × the
  period's fraction of a year (amortized months ÷ 12), charged on the opening value (no
  compounding inside the period). The **first period** counts its months from the first month
  of the convention (in service 10 Apr, half month → 9 months of a calendar year: 9/12 of the
  rate). With the **fiscal year** given (``year`` — what the depreciation runs pass), the opening
  value is the one at the start of the fiscal year (``year_opening_accumulated``) and the charge is
  the cumulative difference ``opening × rate × months of the year to the period's end / 12 −
  charged so far in the year``: twelve monthly runs equal the annual amount to the cent (no
  monthly compounding), the rounding absorbed by the year's last month.

Both never take the net book value below the residual value and never charge a negative amount.
``schedule(settings, periods, accumulated_before)`` chains periods: each one's closing
accumulated amortization is the next one's opening.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Sequence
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
    #: The day the asset left service (I-05 disposals): no month after its last month is charged.
    disposal_date: dt.date | None = None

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
            disposal_date=getattr(asset, "disposal_date", None),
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
    #: Accumulated amortization at the start of the period's fiscal year (with ``years`` only).
    year_opening_accumulated: Decimal | None = None


def cents(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def first_month(in_service_date: dt.date, convention: ConventionName = "full_month") -> dt.date:
    """The first day of the first month amortized (module docstring)."""
    month = in_service_date.replace(day=1)
    if convention == "half_month" and in_service_date.day > HALF_MONTH_LAST_DAY:
        return add_months(month, 1)
    return month


def stop_month(
    disposal_date: dt.date | None, convention: ConventionName = "full_month"
) -> dt.date | None:
    """The first day of the first month **not** amortized after a disposal (module docstring);
    None while the asset is in service."""
    if disposal_date is None:
        return None
    month = disposal_date.replace(day=1)
    if convention == "half_month" and disposal_date.day <= HALF_MONTH_LAST_DAY:
        return month
    return add_months(month, 1)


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


def months_in(period: Period, first: dt.date, stop: dt.date | None = None) -> int:
    """How many amortized months (from ``first``, before ``stop`` when the asset left service)
    begin inside ``period``."""
    after_end = months_before(period.end + dt.timedelta(days=1), first)
    before_start = months_before(period.start, first)
    if stop is not None:
        cap = months_before(stop, first)
        after_end, before_start = min(after_end, cap), min(before_start, cap)
    return max(after_end - before_start, 0)


def amortized_months(settings: BookSettings, period: Period) -> int:
    """The months of ``period`` the asset is amortized for: from its first month (convention) up
    to its last (disposal)."""
    first = first_month(settings.in_service_date, settings.convention)
    return months_in(period, first, stop_month(settings.disposal_date, settings.convention))


def straight_amount(settings: BookSettings, months: int) -> Decimal:
    """The straight-line amount of the first ``months`` of the life, to the cent:
    ``(cost − residual) × months / life`` (all of it once the life is over)."""
    assert settings.life_months is not None  # noqa: S101 — BookSettings checks it
    elapsed = min(max(months, 0), settings.life_months)
    return cents(settings.depreciable * elapsed / settings.life_months)


def straight_line_charge(
    settings: BookSettings, period: Period, accumulated_before: Decimal = ZERO
) -> Decimal:
    """The straight-line charge of ``period`` (module docstring)."""
    assert settings.life_months is not None  # noqa: S101 — BookSettings checks it
    accumulated = Decimal(accumulated_before)
    remaining = settings.depreciable - accumulated
    first = first_month(settings.in_service_date, settings.convention)
    months = amortized_months(settings, period)
    if remaining <= 0 or months == 0:
        return ZERO
    elapsed = months_before(period.start, first)
    life_left = settings.life_months - elapsed
    if life_left <= months:
        return cents(remaining)
    if accumulated == straight_amount(settings, elapsed):  # on the straight-line path
        return min(straight_amount(settings, elapsed + months) - accumulated, cents(remaining))
    return min(cents(remaining * months / life_left), cents(remaining))


def declining_balance_charge(
    settings: BookSettings,
    period: Period,
    accumulated_before: Decimal = ZERO,
    *,
    year: Period | None = None,
    year_opening_accumulated: Decimal | None = None,
) -> Decimal:
    """The declining-balance charge of ``period`` (module docstring); on the fiscal-year basis
    when ``year`` (the fiscal year containing the period, from where the asset's amortization is
    tracked) is given."""
    assert settings.rate is not None  # noqa: S101 — BookSettings checks it
    accumulated = Decimal(accumulated_before)
    headroom = Decimal(settings.cost) - accumulated - Decimal(settings.residual)
    if headroom <= 0 or amortized_months(settings, period) == 0:
        return ZERO
    rate = Decimal(settings.rate) / 100
    if year is None:
        opening = Decimal(settings.cost) - accumulated
        months = amortized_months(settings, period)
        return min(cents(opening * rate * months / MONTHS_A_YEAR), cents(headroom))
    at_start = accumulated if year_opening_accumulated is None else year_opening_accumulated
    opening = Decimal(settings.cost) - Decimal(at_start)
    to_end = amortized_months(settings, Period(year.start, period.end))
    annual_to_end = cents(opening * rate * to_end / MONTHS_A_YEAR)
    charged_in_year = accumulated - Decimal(at_start)
    return min(max(annual_to_end - charged_in_year, ZERO), cents(headroom))


def charge(
    settings: BookSettings,
    period: Period,
    accumulated_before: Decimal = ZERO,
    *,
    year: Period | None = None,
    year_opening_accumulated: Decimal | None = None,
) -> Decimal:
    """The book charge of ``period`` with the asset's method (``year``: declining balance on
    the fiscal-year basis; straight-line doesn't need it — its rounding is cumulative over the
    life)."""
    if settings.method == "sl":
        return straight_line_charge(settings, period, accumulated_before)
    return declining_balance_charge(
        settings,
        period,
        accumulated_before,
        year=year,
        year_opening_accumulated=year_opening_accumulated,
    )


def year_of(years: Sequence[Period], period: Period) -> Period:
    """The fiscal year of ``years`` containing ``period`` (``ValueError`` when none does)."""
    for year in years:
        if year.start <= period.start and period.end <= year.end:
            return year
    raise ValueError(f"no fiscal year contains {period.start} … {period.end}")


def schedule(
    settings: BookSettings,
    periods: Iterable[Period],
    accumulated_before: Decimal = ZERO,
    *,
    years: Sequence[Period] | None = None,
    year_opening_accumulated: Decimal | None = None,
) -> list[BookCharge]:
    """The book amortization of consecutive ``periods``, starting with ``accumulated_before``
    already amortized (opening accumulated amortization).

    ``years`` — the organisation's fiscal years covering the periods (each period inside one):
    declining balance is then worked out on each fiscal year's opening value (the runs, I-02-T03);
    ``year_opening_accumulated`` is the accumulated amortization at the start of the first
    period's fiscal year when the first period starts inside it (a run following an earlier run
    of the same year). A first period starting inside its year without it — amortization tracked
    from the register's start date — counts the year from that period's start."""
    accumulated = Decimal(accumulated_before)
    rows = []
    current: Period | None = None
    tracked: Period | None = None
    at_start: Decimal | None = None
    for period in periods:
        year: Period | None = None
        if years is not None:
            found = year_of(years, period)
            if current is None or found != current:
                if current is None and year_opening_accumulated is not None:
                    at_start = Decimal(year_opening_accumulated)
                    tracked_from = found.start
                else:
                    at_start = accumulated
                    tracked_from = max(found.start, period.start)
                current = found
                tracked = Period(tracked_from, found.end)
            year = tracked
        opening_nbv = Decimal(settings.cost) - accumulated
        amount = charge(settings, period, accumulated, year=year, year_opening_accumulated=at_start)
        accumulated += amount
        rows.append(
            BookCharge(
                period=period,
                months=amortized_months(settings, period),
                opening_nbv=cents(opening_nbv),
                charge=amount,
                closing_nbv=cents(opening_nbv - amount),
                accumulated=cents(accumulated),
                year_opening_accumulated=cents(at_start) if at_start is not None else None,
            )
        )
    return rows
