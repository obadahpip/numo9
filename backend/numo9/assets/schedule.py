"""Schedule preview (I-01-T09): an asset → its periods with book amortization and CCA.

``schedule_preview(book, tax, periods, opening_accumulated)`` is a **pure function** (no
database): the asset form's live five-year preview (I-01-T17) and the API's
``assets/schedule-preview`` call it through ``asset_preview(asset)``, which builds the inputs from
a ``FixedAsset`` (saved or not) and the organisation's fiscal years.

Accounting book — ``numo9.assets.book`` (shared with I-02's runs): straight-line or declining
balance with the full-month / half-month convention, never below residual.

Tax book — CCA of the asset on its own, as if it were alone in its class (``cca_schedule``; the
class pools, discretionary claims and dispositions are I-03's):

- the addition is the capital cost, limited to the class's prescribed cost (``cost_cap``,
  Class 10.1 passenger vehicles, Class 54) — the UCC starts from it in the tax year the asset
  becomes available for use (its in-service date);
- **declining-balance classes** — maximum CCA = UCC × rate. In the year of the addition the
  rate applies to: the whole addition for immediate expensing property (the full cost is
  deducted; the annual limit shared by associated corporations is not checked here); 1.5 × the
  addition with the Accelerated Investment Incentive for property available for use before 2024,
  1 × from 2024 to 2027 (the half-year rule suspended) — ``AII_FACTORS``, data; ½ × the addition
  under the half-year rule (Reg. 1100(2)); else the whole addition. The CCA never takes the UCC
  below zero (Class 12, 100 %);
- **straight-line classes** (Class 13, leasehold improvements) — the addition over the lease
  term: the asset's useful life stands in for the term, at least 5 and at most 40 years
  (Schedule III); halved in the first year under the half-year rule;
- a short tax year (a period under 365 days) prorates the CCA by days ÷ 365.

Class 8, 10,000.00 in service mid-year: year 1 CCA 10,000 × 20 % × ½ = 1,000.00 (UCC 9,000.00),
year 2 9,000 × 20 % = 1,800.00 — the deliverable's acceptance fixture.

Each row gives the book's opening net book value, charge and closing value, and the tax book's
opening UCC, CCA and closing UCC. When a book can't be calculated yet (a draft without a cost, a
useful life or a CCA class) its columns are empty and ``problems`` names the missing fields — the
form's "can't calculate" state.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from .book import ZERO, BookSettings, IncompleteSettings, Period, cents
from .book import schedule as book_schedule

DAYS_A_YEAR = 365
#: Accelerated Investment Incentive first-year factors by the day property becomes available for
#: use (first day, last day inclusive or None): 1.5 × up to 2023, 1 × (half-year rule suspended)
#: from 2024 to 2027; none afterwards (the half-year rule applies again).
AII_FACTORS: tuple[tuple[dt.date, dt.date | None, Decimal], ...] = (
    (dt.date(2018, 11, 21), dt.date(2023, 12, 31), Decimal("1.5")),
    (dt.date(2024, 1, 1), dt.date(2027, 12, 31), Decimal("1")),
)
HALF = Decimal("0.5")
#: Class 13: the lease term is taken as at least 5 and at most 40 years (Schedule III).
LEASE_TERM_MIN_MONTHS = 60
LEASE_TERM_MAX_MONTHS = 480
#: Years the asset form previews.
PREVIEW_YEARS = 5


@dataclass(frozen=True)
class TaxSettings:
    """What the tax book needs for one asset's CCA."""

    cost: Decimal
    class_no: str
    method: str
    available_for_use: dt.date
    rate: Decimal | None = None
    half_year_rule: bool = True
    aii: bool = False
    immediate_expensing: bool = False
    cost_cap: Decimal | None = None
    term_months: int | None = None

    def __post_init__(self) -> None:
        if self.method == "db" and not self.rate:
            raise IncompleteSettings(["cca_class"])

    @property
    def addition(self) -> Decimal:
        """The capital cost added to the class: the cost, at most the prescribed limit."""
        cost = Decimal(self.cost)
        if self.cost_cap is not None:
            cost = min(cost, Decimal(self.cost_cap))
        return cents(cost)

    @classmethod
    def of(cls, asset: Any) -> TaxSettings:
        """The tax settings of a ``FixedAsset``; ``IncompleteSettings`` names what is missing."""
        missing = [
            name
            for name, value in (
                ("cost", asset.cost),
                ("in_service_date", asset.in_service_date),
                ("cca_class", asset.cca_class_id if hasattr(asset, "cca_class_id") else None),
            )
            if not value
        ]
        if missing:
            raise IncompleteSettings(missing)
        cca = asset.cca_class
        return cls(
            cost=Decimal(asset.cost),
            class_no=cca.class_no,
            method=cca.method,
            available_for_use=asset.in_service_date,
            rate=Decimal(cca.rate) if cca.rate is not None else None,
            half_year_rule=bool(asset.half_year_rule),
            aii=bool(asset.aii_flag),
            immediate_expensing=bool(asset.immediate_expensing),
            cost_cap=Decimal(cca.cost_cap) if cca.cost_cap is not None else None,
            term_months=int(asset.useful_life_months) if asset.useful_life_months else None,
        )


@dataclass(frozen=True)
class CCAYear:
    """One tax year of an asset's CCA."""

    period: Period
    ucc_opening: Decimal
    addition: Decimal
    cca: Decimal
    ucc_closing: Decimal


@dataclass(frozen=True)
class PreviewRow:
    """One period of the preview: both books side by side (``None`` where a book can't be
    calculated)."""

    period: Period
    book_opening_nbv: Decimal | None
    book_charge: Decimal | None
    book_closing_nbv: Decimal | None
    ucc_opening: Decimal | None
    cca: Decimal | None
    ucc_closing: Decimal | None


@dataclass(frozen=True)
class SchedulePreview:
    rows: tuple[PreviewRow, ...]
    #: Fields missing per book: ``{"book": [...], "tax": [...]}`` (empty when calculable).
    problems: dict[str, tuple[str, ...]] = field(default_factory=dict)

    @property
    def total_book(self) -> Decimal:
        return sum((r.book_charge or ZERO for r in self.rows), ZERO)

    @property
    def total_cca(self) -> Decimal:
        return sum((r.cca or ZERO for r in self.rows), ZERO)


def aii_factor(day: dt.date) -> Decimal | None:
    """The Accelerated Investment Incentive first-year factor for property available for use on
    ``day`` (None when the incentive no longer applies)."""
    for first, last, factor in AII_FACTORS:
        if first <= day and (last is None or day <= last):
            return factor
    return None


def _year_fraction(period: Period) -> Decimal:
    return Decimal(1) if period.days >= DAYS_A_YEAR else Decimal(period.days) / DAYS_A_YEAR


def _first_year_base(tax: TaxSettings, addition: Decimal) -> Decimal:
    """What the rate applies to in the year of the addition (module docstring)."""
    if tax.immediate_expensing:
        return addition
    if tax.aii:
        factor = aii_factor(tax.available_for_use)
        if factor is not None:
            return addition * factor
    return addition * HALF if tax.half_year_rule else addition


def cca_schedule(tax: TaxSettings, periods: Sequence[Period]) -> list[CCAYear]:
    """The asset's CCA in each tax year of ``periods`` (consecutive; the year the asset becomes
    available for use must be one of them — years before it are zeros)."""
    if periods and tax.available_for_use < periods[0].start:
        raise ValueError("the periods must start with the tax year of the addition")
    ucc = ZERO
    added = False
    straight_line_amount = ZERO
    rows: list[CCAYear] = []
    for period in periods:
        opening = ucc
        addition = ZERO
        first_year = False
        if not added and period.start <= tax.available_for_use <= period.end:
            addition, added, first_year = tax.addition, True, True
        if not added:
            rows.append(CCAYear(period, ZERO, ZERO, ZERO, ZERO))
            continue
        ucc_before = opening + addition
        fraction = _year_fraction(period)
        if tax.immediate_expensing and first_year:
            amount = ucc_before
        elif tax.method == "sl":
            term = min(
                max(tax.term_months or LEASE_TERM_MIN_MONTHS, LEASE_TERM_MIN_MONTHS),
                LEASE_TERM_MAX_MONTHS,
            )
            if first_year:
                straight_line_amount = tax.addition * 12 / term
            amount = straight_line_amount
            if first_year and tax.half_year_rule:
                amount = amount * HALF
            amount = amount * fraction
        else:
            assert tax.rate is not None  # noqa: S101 — TaxSettings checks it
            base = opening + (_first_year_base(tax, addition) if first_year else ZERO)
            amount = base * Decimal(tax.rate) / 100 * fraction
        amount = min(cents(amount), cents(ucc_before))
        ucc = ucc_before - amount
        rows.append(CCAYear(period, cents(opening), addition, amount, cents(ucc)))
    return rows


def schedule_preview(
    book: BookSettings | None,
    tax: TaxSettings | None,
    periods: Sequence[Period],
    *,
    opening_accumulated: Decimal = ZERO,
    problems: dict[str, tuple[str, ...]] | None = None,
) -> SchedulePreview:
    """Both books over ``periods`` (module docstring). ``tax`` periods before the addition year
    are allowed: the CCA is worked out from the addition year and the earlier rows shown empty
    of CCA; ``book`` starts with ``opening_accumulated`` amortized."""
    charges = book_schedule(book, periods, opening_accumulated) if book is not None else None
    years: list[CCAYear] | None = None
    if tax is not None and periods:
        shown = [p for p in periods if p.end >= tax.available_for_use]
        years = cca_schedule(tax, shown) if shown else []
        missing_rows = len(periods) - len(years)
        years = [CCAYear(p, ZERO, ZERO, ZERO, ZERO) for p in periods[:missing_rows]] + years
    rows = []
    for index, period in enumerate(periods):
        b = charges[index] if charges is not None else None
        t = years[index] if years is not None else None
        rows.append(
            PreviewRow(
                period=period,
                book_opening_nbv=b.opening_nbv if b else None,
                book_charge=b.charge if b else None,
                book_closing_nbv=b.closing_nbv if b else None,
                ucc_opening=t.ucc_opening if t else None,
                cca=t.cca if t else None,
                ucc_closing=t.ucc_closing if t else None,
            )
        )
    return SchedulePreview(tuple(rows), dict(problems or {}))


# ---- from a FixedAsset (reads the organisation's fiscal years) ----------------------------------


def fiscal_periods(organisation: Any, first_day: dt.date, years: int) -> list[Period]:
    """``years`` consecutive fiscal years of the organisation from the one containing
    ``first_day`` — tax years are whole fiscal years."""
    from numo9.ledger.period_close import fiscal_year_of

    periods: list[Period] = []
    day = first_day
    for _ in range(years):
        start, end = fiscal_year_of(organisation, day)
        periods.append(Period(start, end))
        day = end + dt.timedelta(days=1)
    return periods


def asset_preview(asset: Any, *, years: int = PREVIEW_YEARS) -> SchedulePreview:
    """The preview of ``asset`` (a ``FixedAsset``, saved or not) over ``years`` fiscal years from
    the one containing the later of its in-service date and the register's start date.

    An asset bought before the start date starts the book from its opening accumulated
    amortization on the start date (the first period's months before the start aren't charged
    again); its CCA is rolled forward from the tax year it became available for use."""
    from .start import bought_before_start, register_start

    problems: dict[str, tuple[str, ...]] = {}
    book: BookSettings | None
    tax: TaxSettings | None
    try:
        book = BookSettings.of(asset)
    except IncompleteSettings as missing:
        book, problems["book"] = None, missing.fields
    try:
        tax = TaxSettings.of(asset)
    except IncompleteSettings as missing:
        tax, problems["tax"] = None, missing.fields
    if asset.in_service_date is None:
        return SchedulePreview((), problems)
    start = register_start(asset.organisation)
    before = bought_before_start(asset, start)
    first_day = max(asset.in_service_date, start.date) if before else asset.in_service_date
    periods = fiscal_periods(asset.organisation, first_day, years)
    opening = Decimal(asset.opening_accum_dep or 0) if before else ZERO
    book_periods = list(periods)
    if before and periods[0].start < start.date:
        book_periods[0] = Period(start.date, periods[0].end)
    shown = schedule_preview(book, None, book_periods, opening_accumulated=opening)
    by_end: dict[dt.date, CCAYear] = {}
    if tax is not None:
        through = fiscal_periods(asset.organisation, tax.available_for_use, 1)
        while through[-1].end < periods[-1].end:
            next_day = through[-1].end + dt.timedelta(days=1)
            through.extend(fiscal_periods(asset.organisation, next_day, 1))
        by_end = {y.period.end: y for y in cca_schedule(tax, through)}
    rows = tuple(
        PreviewRow(
            period=period,
            book_opening_nbv=row.book_opening_nbv,
            book_charge=row.book_charge,
            book_closing_nbv=row.book_closing_nbv,
            ucc_opening=by_end[period.end].ucc_opening if tax is not None else None,
            cca=by_end[period.end].cca if tax is not None else None,
            ucc_closing=by_end[period.end].ucc_closing if tax is not None else None,
        )
        for period, row in zip(periods, shown.rows, strict=True)
    )
    return SchedulePreview(rows, problems)


def preview_json(preview: SchedulePreview) -> dict[str, Any]:
    """The API's shape: amounts as strings with two decimals, empty book columns as null."""

    def money(value: Decimal | None) -> str | None:
        return None if value is None else f"{value:.2f}"

    return {
        "rows": [
            {
                "start": row.period.start.isoformat(),
                "end": row.period.end.isoformat(),
                "book_opening_nbv": money(row.book_opening_nbv),
                "book_charge": money(row.book_charge),
                "book_closing_nbv": money(row.book_closing_nbv),
                "ucc_opening": money(row.ucc_opening),
                "cca": money(row.cca),
                "ucc_closing": money(row.ucc_closing),
            }
            for row in preview.rows
        ],
        "totals": {
            "book_charge": money(preview.total_book),
            "cca": money(preview.total_cca),
        },
        "problems": {k: list(v) for k, v in preview.problems.items()},
    }
