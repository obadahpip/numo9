"""The steps of the corporate tax computation as pure functions (G-08-T05 … T10).

Every function takes plain values (``Decimal`` amounts, dates, tuples) and returns plain values,
so the steps are tested without a database and the same figures are stored in a version's
``steps`` JSON. Amounts are rounded half-up to the cent at each step's result (``to_money``).

1–3 ``income_steps`` (G-08-T05) — accounting net income (accounting book, without the
    computation's own provision journals), the Schedule 1 additions and deductions by category
    (K-07-T12, plus a CCA claim not posted yet) and **net income for tax** = accounting NI +
    additions − deductions.
4   ``loss_steps`` (G-08-T06) — non-capital losses carried forward (I-03-T15's table) applied
    **oldest first**: never more than the losses available nor net income for tax (refused with
    ``tax.corporate.loss_too_much`` naming the maximum); empty request = the maximum; losses older
    than the carry-forward period (``rules()``: 20 years, data) are expired and not offered. A loss
    year (net income for tax ≤ 0) applies nothing and creates a loss of −NI for tax.
    **Taxable income** = NI for tax − loss applied (never below 0).
5   ``federal_steps`` (G-08-T07) — the business limit = the federal limit (data, pro-rated by days
    when it changes in the year) × the corporation's share (associated group) × (1 − the entered
    reduction %) × days / 365 for a **short tax year**; a CCPC's taxable income up to that limit
    at the small business rate, the rest at the general rate (both data, pro-rated by days); a
    non-CCPC has no small business deduction. Each part's tax is rounded to the cent.
6   ``provincial_steps`` (G-08-T08) — taxable income allocated to each province of permanent
    establishment by its allocation % (the last province takes the rounding cent, so the parts add
    up to taxable income). In each province the small business part is the income eligible under
    **that province's** limit (data: e.g. Saskatchewan 600,000, Nova Scotia 700,000; shared,
    reduced and pro-rated like the federal one) × the allocation %, never more than the province's
    allocated income; the rest is at the provincial general rate. A non-CCPC pays the general rate.
7   ``balance_steps`` (G-08-T09) — total tax = federal + provincial; instalments and credits paid
    (manual entries now, G-09 later); **balance = total − paid** (negative: a refund); the balance
    due day from the data rules (2 months after the year end, 3 for a CCPC claiming the small
    business deduction with taxable income within the limit in the rules).
8   ``instalment_steps`` (G-08-T10) — the next tax year's instalment schedule from the data rules:
    none when this year's total tax is at or below the threshold (3,000.00); **quarterly** for a
    CCPC that claimed the small business deduction with taxable income within the quarterly limit
    (the accountant checks taxable capital and compliance), otherwise **monthly**; the amount is
    this year's total tax ÷ 4 or ÷ 12 (the "prior year" option; the last instalment takes the
    rounding cents), due the last day of each complete month / quarter of the next tax year.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from typing import Any

from .rates import DAYS_IN_YEAR, PeriodRate, format_percent, to_money

ZERO = Decimal("0.00")


def cents(value: Decimal) -> str:
    return f"{Decimal(value):.2f}"


@dataclass(frozen=True)
class Adjustment:
    """One Schedule 1 line: a category's effect on net income for tax (``amount`` positive)."""

    key: str
    label: str
    schedule1_line: str
    kind: str  # "addition" | "deduction"
    amount: Decimal
    source: str = "schedule1"  # "schedule1" (K-07 ledger) | "cca_pending" (I-03, not posted)
    journals: tuple[dict[str, Any], ...] = field(default=())

    @property
    def signed(self) -> Decimal:
        return self.amount if self.kind == "addition" else -self.amount

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "schedule1_line": self.schedule1_line,
            "kind": self.kind,
            "amount": cents(self.amount),
            "source": self.source,
            "journals": list(self.journals),
        }


@dataclass(frozen=True)
class IncomeSteps:
    accounting_net_income: Decimal
    additions: tuple[Adjustment, ...]
    deductions: tuple[Adjustment, ...]

    @property
    def total_additions(self) -> Decimal:
        return sum((a.amount for a in self.additions), ZERO)

    @property
    def total_deductions(self) -> Decimal:
        return sum((a.amount for a in self.deductions), ZERO)

    @property
    def net_income_for_tax(self) -> Decimal:
        return self.accounting_net_income + self.total_additions - self.total_deductions

    def as_dict(self) -> dict[str, Any]:
        return {
            "accounting_net_income": cents(self.accounting_net_income),
            "additions": [a.as_dict() for a in self.additions],
            "deductions": [a.as_dict() for a in self.deductions],
            "total_additions": cents(self.total_additions),
            "total_deductions": cents(self.total_deductions),
            "net_income_for_tax": cents(self.net_income_for_tax),
        }


def income_steps(accounting_net_income: Decimal, adjustments: list[Adjustment]) -> IncomeSteps:
    """Steps 1–3: split the adjustments into additions and deductions (zero lines dropped)."""
    kept = [a for a in adjustments if a.amount != ZERO]
    return IncomeSteps(
        Decimal(accounting_net_income),
        tuple(a for a in kept if a.kind == "addition"),
        tuple(a for a in kept if a.kind == "deduction"),
    )


@dataclass(frozen=True)
class AvailableLoss:
    """A non-capital loss carried forward: its year, what is left and the last year it can be
    applied."""

    loss_year: int
    remaining: Decimal
    last_year: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "loss_year": self.loss_year,
            "remaining": cents(self.remaining),
            "last_year": self.last_year,
        }


def available_losses(
    rows: list[tuple[int, Decimal]], tax_year: int, carry_forward_years: int
) -> tuple[tuple[AvailableLoss, ...], tuple[AvailableLoss, ...]]:
    """(available, expired) losses for ``tax_year`` from ``(loss year, remaining)`` rows: only
    earlier years with something left; expired when ``tax_year`` is past ``loss year + period``."""
    usable: list[AvailableLoss] = []
    expired: list[AvailableLoss] = []
    for loss_year, remaining in sorted(rows):
        if loss_year >= tax_year or Decimal(remaining) <= ZERO:
            continue
        loss = AvailableLoss(loss_year, Decimal(remaining), loss_year + carry_forward_years)
        (usable if tax_year <= loss.last_year else expired).append(loss)
    return tuple(usable), tuple(expired)


class LossTooMuch(Exception):
    """The loss to apply is negative or more than can be applied."""

    code = "tax.corporate.loss_too_much"

    def __init__(self, maximum: Decimal) -> None:
        from django.utils.translation import gettext as _

        self.maximum = maximum
        self.message = _(
            "You can apply at most %(maximum)s (available losses and net income for tax)."
        ) % {"maximum": cents(maximum)}
        super().__init__(self.message)


@dataclass(frozen=True)
class LossSteps:
    net_income_for_tax: Decimal
    available: tuple[AvailableLoss, ...]
    expired: tuple[AvailableLoss, ...]
    requested: Decimal | None
    maximum: Decimal
    applied: Decimal
    allocation: tuple[tuple[int, Decimal], ...]  # (loss year, amount), oldest first
    loss_created: Decimal

    @property
    def taxable_income(self) -> Decimal:
        return max(ZERO, self.net_income_for_tax - self.applied)

    @property
    def total_available(self) -> Decimal:
        return sum((loss.remaining for loss in self.available), ZERO)

    def as_dict(self) -> dict[str, Any]:
        return {
            "available": [loss.as_dict() for loss in self.available],
            "expired": [loss.as_dict() for loss in self.expired],
            "total_available": cents(self.total_available),
            "requested": None if self.requested is None else cents(self.requested),
            "maximum": cents(self.maximum),
            "applied": cents(self.applied),
            "allocation": [
                {"loss_year": year, "amount": cents(amount)} for year, amount in self.allocation
            ],
            "loss_created": cents(self.loss_created),
            "taxable_income": cents(self.taxable_income),
        }


def loss_steps(
    net_income_for_tax: Decimal,
    available: tuple[AvailableLoss, ...],
    requested: Decimal | None = None,
    expired: tuple[AvailableLoss, ...] = (),
) -> LossSteps:
    """Step 4 (module docstring)."""
    income = Decimal(net_income_for_tax)
    total = sum((loss.remaining for loss in available), ZERO)
    maximum = max(ZERO, min(total, income))
    applied = maximum if requested is None else Decimal(requested)
    if applied < ZERO or applied > maximum:
        raise LossTooMuch(maximum)
    allocation: list[tuple[int, Decimal]] = []
    left = applied
    for loss in sorted(available, key=lambda item: item.loss_year):
        if left <= ZERO:
            break
        take = min(loss.remaining, left)
        allocation.append((loss.loss_year, take))
        left -= take
    return LossSteps(
        net_income_for_tax=income,
        available=available,
        expired=expired,
        requested=None if requested is None else Decimal(requested),
        maximum=maximum,
        applied=applied,
        allocation=tuple(allocation),
        loss_created=max(ZERO, -income),
    )


@dataclass(frozen=True)
class LimitTerms:
    """How the business limit is shared, reduced and pro-rated for the year."""

    share: Decimal = Decimal("100")  # % of the associated group's limit
    reduction: Decimal = Decimal("0")  # % ground down (taxable capital / passive income)
    days: int = DAYS_IN_YEAR
    is_short: bool = False

    @property
    def factor(self) -> Fraction:
        value = Fraction(self.share) / 100 * (1 - Fraction(self.reduction) / 100)
        if self.is_short:
            value *= Fraction(min(self.days, DAYS_IN_YEAR), DAYS_IN_YEAR)
        return value

    def as_dict(self) -> dict[str, Any]:
        return {
            "share": cents(self.share),
            "reduction": cents(self.reduction),
            "days": self.days,
            "is_short": self.is_short,
            "fraction": f"{min(self.days, DAYS_IN_YEAR)}/{DAYS_IN_YEAR}" if self.is_short else "1",
        }


def business_limit(base: Fraction | None, terms: LimitTerms) -> Decimal:
    """The year's business limit from the data limit and the terms (module docstring)."""
    if base is None:
        return ZERO
    return to_money(base * terms.factor)


def tax_at(income: Decimal, rate: PeriodRate) -> Decimal:
    """``income × rate``, half-up to the cent (the rate is exact, pro-rated by days)."""
    return to_money(Fraction(income) * rate.percent / 100)


@dataclass(frozen=True)
class FederalSteps:
    taxable_income: Decimal
    ccpc: bool
    terms: LimitTerms
    limit: Decimal
    small: PeriodRate
    general: PeriodRate
    small_income: Decimal
    general_income: Decimal
    small_tax: Decimal
    general_tax: Decimal

    @property
    def total(self) -> Decimal:
        return self.small_tax + self.general_tax

    def as_dict(self) -> dict[str, Any]:
        return {
            "ccpc": self.ccpc,
            "terms": self.terms.as_dict(),
            "base_limit": (
                None
                if self.small.business_limit is None
                else cents(to_money(self.small.business_limit))
            ),
            "business_limit": cents(self.limit),
            "small_business": {
                "income": cents(self.small_income),
                "rate": format_percent(self.small.percent),
                "tax": cents(self.small_tax),
                "rate_detail": self.small.as_dict(),
            },
            "general": {
                "income": cents(self.general_income),
                "rate": format_percent(self.general.percent),
                "tax": cents(self.general_tax),
                "rate_detail": self.general.as_dict(),
            },
            "total": cents(self.total),
        }


def federal_steps(
    taxable_income: Decimal,
    *,
    ccpc: bool,
    small: PeriodRate,
    general: PeriodRate,
    terms: LimitTerms,
) -> FederalSteps:
    """Step 5 (module docstring)."""
    income = max(ZERO, Decimal(taxable_income))
    limit = business_limit(small.business_limit, terms) if ccpc else ZERO
    small_income = min(income, limit)
    general_income = income - small_income
    return FederalSteps(
        taxable_income=income,
        ccpc=ccpc,
        terms=terms,
        limit=limit,
        small=small,
        general=general,
        small_income=small_income,
        general_income=general_income,
        small_tax=tax_at(small_income, small),
        general_tax=tax_at(general_income, general),
    )


@dataclass(frozen=True)
class ProvinceTax:
    province: str
    percent: Decimal
    allocated_income: Decimal
    limit: Decimal
    small: PeriodRate
    general: PeriodRate
    small_income: Decimal
    general_income: Decimal
    small_tax: Decimal
    general_tax: Decimal

    @property
    def total(self) -> Decimal:
        return self.small_tax + self.general_tax

    def as_dict(self) -> dict[str, Any]:
        return {
            "province": self.province,
            "percent": cents(self.percent),
            "allocated_income": cents(self.allocated_income),
            "business_limit": cents(self.limit),
            "small_business": {
                "income": cents(self.small_income),
                "rate": format_percent(self.small.percent),
                "tax": cents(self.small_tax),
                "rate_detail": self.small.as_dict(),
            },
            "general": {
                "income": cents(self.general_income),
                "rate": format_percent(self.general.percent),
                "tax": cents(self.general_tax),
                "rate_detail": self.general.as_dict(),
            },
            "total": cents(self.total),
        }


@dataclass(frozen=True)
class ProvincialSteps:
    provinces: tuple[ProvinceTax, ...]

    @property
    def total(self) -> Decimal:
        return sum((p.total for p in self.provinces), ZERO)

    def as_dict(self) -> dict[str, Any]:
        return {"provinces": [p.as_dict() for p in self.provinces], "total": cents(self.total)}


def provincial_steps(
    taxable_income: Decimal,
    *,
    ccpc: bool,
    allocations: list[tuple[str, Decimal]],
    rates: dict[str, tuple[PeriodRate, PeriodRate]],
    terms: LimitTerms,
) -> ProvincialSteps:
    """Step 6 (module docstring). ``rates`` — province → (small business, general)."""
    income = max(ZERO, Decimal(taxable_income))
    results: list[ProvinceTax] = []
    given = ZERO
    for index, (province, percent) in enumerate(allocations):
        share = Fraction(Decimal(percent)) / 100
        last = index == len(allocations) - 1
        allocated = income - given if last else to_money(Fraction(income) * share)
        given += allocated
        small_rate, general_rate = rates[province]
        limit = business_limit(small_rate.business_limit, terms) if ccpc else ZERO
        small_income = min(allocated, to_money(Fraction(min(income, limit)) * share))
        general_income = allocated - small_income
        results.append(
            ProvinceTax(
                province=province,
                percent=Decimal(percent),
                allocated_income=allocated,
                limit=limit,
                small=small_rate,
                general=general_rate,
                small_income=small_income,
                general_income=general_income,
                small_tax=tax_at(small_income, small_rate),
                general_tax=tax_at(general_income, general_rate),
            )
        )
    return ProvincialSteps(tuple(results))


def add_months(day: dt.date, months: int) -> dt.date:
    """``day`` + ``months``; a month-end day stays at the month's end (31 Dec + 2 → 28/29 Feb)."""
    import calendar

    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    last = calendar.monthrange(year, month)[1]
    month_end = day.day == calendar.monthrange(day.year, day.month)[1]
    return dt.date(year, month, last if month_end else min(day.day, last))


@dataclass(frozen=True)
class Payment:
    paid_on: dt.date
    amount: Decimal
    reference: str = ""
    source: str = "manual"

    def as_dict(self) -> dict[str, Any]:
        return {
            "paid_on": self.paid_on.isoformat(),
            "amount": cents(self.amount),
            "reference": self.reference,
            "source": self.source,
        }


@dataclass(frozen=True)
class BalanceSteps:
    federal: Decimal
    provincial: Decimal
    payments: tuple[Payment, ...]
    due_date: dt.date
    due_months: int

    @property
    def total_tax(self) -> Decimal:
        return self.federal + self.provincial

    @property
    def paid(self) -> Decimal:
        return sum((p.amount for p in self.payments), ZERO)

    @property
    def balance(self) -> Decimal:
        return self.total_tax - self.paid

    @property
    def position(self) -> str:
        if self.balance > ZERO:
            return "owing"
        return "refund" if self.balance < ZERO else "nil"

    def as_dict(self) -> dict[str, Any]:
        return {
            "federal": cents(self.federal),
            "provincial": cents(self.provincial),
            "total_tax": cents(self.total_tax),
            "payments": [p.as_dict() for p in self.payments],
            "paid": cents(self.paid),
            "balance": cents(self.balance),
            "position": "owing"
            if self.balance > ZERO
            else "refund"
            if self.balance < ZERO
            else "nil",
            "due_date": self.due_date.isoformat(),
            "due_months": self.due_months,
        }


def balance_steps(
    *,
    federal: Decimal,
    provincial: Decimal,
    payments: tuple[Payment, ...],
    year_end: dt.date,
    ccpc_small_business: bool,
    taxable_income: Decimal,
    rules: dict[str, Any],
) -> BalanceSteps:
    """Step 7 (module docstring). ``ccpc_small_business`` — a CCPC that claimed the SBD."""
    due = rules["balance_due"]
    months = int(due["months_after_year_end"])
    if ccpc_small_business and Decimal(taxable_income) <= Decimal(
        due["ccpc_sbd_taxable_income_max"]
    ):
        months = int(due["ccpc_sbd_months_after_year_end"])
    return BalanceSteps(
        federal=Decimal(federal),
        provincial=Decimal(provincial),
        payments=tuple(sorted(payments, key=lambda p: p.paid_on)),
        due_date=add_months(year_end, months),
        due_months=months,
    )


def month_end(day: dt.date) -> dt.date:
    import calendar

    return dt.date(day.year, day.month, calendar.monthrange(day.year, day.month)[1])


@dataclass(frozen=True)
class InstalmentSteps:
    required: bool
    frequency: str  # "monthly" | "quarterly" | "none"
    basis: Decimal
    schedule: tuple[tuple[dt.date, Decimal], ...]
    threshold: Decimal

    @property
    def total(self) -> Decimal:
        return sum((amount for _d, amount in self.schedule), ZERO)

    def as_dict(self) -> dict[str, Any]:
        return {
            "required": self.required,
            "frequency": self.frequency,
            "basis": cents(self.basis),
            "threshold": cents(self.threshold),
            "schedule": [
                {"due_date": day.isoformat(), "amount": cents(amount)}
                for day, amount in self.schedule
            ],
            "total": cents(self.total),
        }


def instalment_steps(
    *,
    total_tax: Decimal,
    year_end: dt.date,
    ccpc_small_business: bool,
    taxable_income: Decimal,
    rules: dict[str, Any],
) -> InstalmentSteps:
    """Step 8 (module docstring)."""
    data = rules["instalments"]
    threshold = Decimal(data["threshold"])
    basis = Decimal(total_tax)
    if basis <= threshold:
        return InstalmentSteps(False, "none", basis, (), threshold)
    quarterly = ccpc_small_business and Decimal(taxable_income) <= Decimal(
        data["quarterly_taxable_income_max"]
    )
    step = 3 if quarterly else 1
    start = year_end + dt.timedelta(days=1)
    next_end = add_months(year_end, 12)
    first = start if start.day == 1 else month_end(start) + dt.timedelta(days=1)
    dates: list[dt.date] = []
    k = 1
    while True:
        due = month_end(add_months(first, k * step - 1))
        if due > next_end:
            break
        dates.append(due)
        k += 1
    count = 4 if quarterly else 12
    each = to_money(Fraction(basis) / count)
    amounts = [each] * len(dates)
    if amounts:
        amounts[-1] = basis - each * (len(dates) - 1)
    return InstalmentSteps(
        True,
        "quarterly" if quarterly else "monthly",
        basis,
        tuple(zip(dates, amounts, strict=True)),
        threshold,
    )


__all__ = [
    "ZERO",
    "InstalmentSteps",
    "instalment_steps",
    "month_end",
    "BalanceSteps",
    "Payment",
    "add_months",
    "balance_steps",
    "ProvinceTax",
    "ProvincialSteps",
    "provincial_steps",
    "FederalSteps",
    "LimitTerms",
    "business_limit",
    "federal_steps",
    "tax_at",
    "Adjustment",
    "AvailableLoss",
    "IncomeSteps",
    "LossSteps",
    "LossTooMuch",
    "available_losses",
    "cents",
    "income_steps",
    "loss_steps",
]
