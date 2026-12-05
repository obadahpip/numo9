"""Running the corporate tax computation of a tax year (G-08-T11).

``gather(organisation, tax_year, loss_to_apply, own_applied)`` reads every input — the tax year's
dates (the CCA claim set's when it exists, else the organisation's year end with the profile's
short first year), the books (``figures.ledger_figures``), the profile and allocations, the
effective-dated rates (``rates.period_rate``), the loss carry-forward table and the instalments
paid — and runs steps 1–8 (``numo9.corptax.steps``). It returns the **inputs snapshot** and the
**step results** as JSON-ready dicts (what a version stores) and the totals. Nothing is written.

Refusals (``ComputationRefused``, nothing written): a day of the year without a rate
(``tax.corporate.rate_missing``), a loss to apply above the maximum
(``tax.corporate.loss_too_much``).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from .figures import ledger_figures
from .losses import losses_for
from .payments import payments_of
from .profile import allocations_of, profile_of
from .rates import RateMissing, period_rate, rules
from .steps import (
    LimitTerms,
    LossTooMuch,
    balance_steps,
    cents,
    federal_steps,
    income_steps,
    instalment_steps,
    loss_steps,
    provincial_steps,
)


class ComputationRefused(Exception):
    """The computation can't run: ``code`` and a translated ``message``."""

    def __init__(self, code: str, message: str, **extra: Any) -> None:
        self.code, self.message, self.extra = code, message, extra
        super().__init__(message)


@dataclass(frozen=True)
class YearDates:
    start: dt.date
    end: dt.date
    regular_start: dt.date

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    @property
    def is_short(self) -> bool:
        return self.start > self.regular_start

    def as_dict(self) -> dict[str, Any]:
        return {
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "days": self.days,
            "is_short": self.is_short,
        }


def year_dates(organisation: Any, tax_year: int) -> YearDates:
    """The CCA claim set's dates when it exists (a short first year set there), else the
    organisation's year end and the profile's first day when it falls in that year."""
    from numo9.assets.cca_claims import claim_set_of
    from numo9.assets.tax_year import TaxYear

    regular = TaxYear.of(organisation, tax_year)
    claims = claim_set_of(organisation, tax_year)
    if claims is not None:
        return YearDates(claims.year_start, claims.year_end, regular.regular_start)
    first = profile_of(organisation).first_tax_year_start
    if first is not None and regular.regular_start <= first <= regular.end:
        return YearDates(first, regular.end, regular.regular_start)
    return YearDates(regular.start, regular.end, regular.regular_start)


@dataclass(frozen=True)
class Result:
    dates: YearDates
    inputs: dict[str, Any]
    steps: dict[str, Any]
    net_income_for_tax: Decimal
    taxable_income: Decimal
    federal_tax: Decimal
    provincial_tax: Decimal
    total_tax: Decimal
    paid: Decimal
    balance: Decimal
    loss_created: Decimal
    loss_allocation: tuple[tuple[int, Decimal], ...]
    cca_feed_version: int


def gather(
    organisation: Any,
    tax_year: int,
    loss_to_apply: Decimal | None = None,
    own_applied: dict[int, Decimal] | None = None,
) -> Result:
    """Run steps 1–8 for the year (module docstring)."""
    data = rules()
    dates = year_dates(organisation, tax_year)
    figures = ledger_figures(organisation, dates.start, dates.end, tax_year)
    profile = profile_of(organisation)
    allocations = allocations_of(organisation)
    terms = LimitTerms(
        share=Decimal(profile.business_limit_share),
        reduction=Decimal(profile.business_limit_reduction),
        days=dates.days,
        is_short=dates.is_short,
    )
    try:
        federal_small = period_rate("CA", "small_business", dates.start, dates.end)
        federal_general = period_rate("CA", "general", dates.start, dates.end)
        provincial_rates = {
            province: (
                period_rate(province, "small_business", dates.start, dates.end),
                period_rate(province, "general", dates.start, dates.end),
            )
            for province, _percent in allocations
        }
    except RateMissing as missing:
        raise ComputationRefused(missing.code, missing.message) from missing
    income = income_steps(figures.accounting_net_income, list(figures.adjustments))
    available, expired = losses_for(organisation, tax_year, own_applied)
    try:
        loss = loss_steps(income.net_income_for_tax, available, loss_to_apply, expired)
    except LossTooMuch as too_much:
        raise ComputationRefused(
            too_much.code, too_much.message, maximum=cents(too_much.maximum)
        ) from too_much
    taxable = loss.taxable_income
    federal = federal_steps(
        taxable, ccpc=profile.ccpc, small=federal_small, general=federal_general, terms=terms
    )
    provincial = provincial_steps(
        taxable,
        ccpc=profile.ccpc,
        allocations=allocations,
        rates=provincial_rates,
        terms=terms,
    )
    small_business = profile.ccpc and federal.small_income > 0
    payments = payments_of(organisation, tax_year)
    balance = balance_steps(
        federal=federal.total,
        provincial=provincial.total,
        payments=payments,
        year_end=dates.end,
        ccpc_small_business=small_business,
        taxable_income=taxable,
        rules=data,
    )
    instalments = instalment_steps(
        total_tax=balance.total_tax,
        year_end=dates.end,
        ccpc_small_business=small_business,
        taxable_income=taxable,
        rules=data,
    )
    warnings: list[dict[str, str]] = []
    if figures.cca_claim_pending > 0:
        warnings.append(
            {
                "code": "tax.corporate.cca_not_posted",
                "message": _(
                    "The CCA claim of %(amount)s isn't posted yet: it is deducted here; post it "
                    "so the tax book shows it."
                )
                % {"amount": cents(figures.cca_claim_pending)},
            }
        )
    if not figures.reconciled:
        warnings.append(
            {
                "code": "tax.corporate.books_not_reconciled",
                "message": _(
                    "The two books don't reconcile: check the Book reconciliation report first."
                ),
            }
        )
    if expired:
        warnings.append(
            {
                "code": "tax.corporate.losses_expired",
                "message": _("Some losses carried forward have expired and are not applied."),
            }
        )
    inputs = {
        "tax_year": tax_year,
        "year": dates.as_dict(),
        "profile": {
            "ccpc": profile.ccpc,
            "business_limit_share": cents(profile.business_limit_share),
            "business_limit_reduction": cents(profile.business_limit_reduction),
            "associated_group_note": profile.associated_group_note,
            "allocations": [
                {"province": province, "percent": cents(percent)}
                for province, percent in allocations
            ],
        },
        "loss_to_apply": None if loss_to_apply is None else cents(loss_to_apply),
        "ledger": {
            "accounting_net_income": cents(figures.accounting_net_income),
            "tax_book_net_income": cents(figures.tax_book_net_income),
            "reconciled": figures.reconciled,
        },
        "cca": {
            "posted": figures.cca_posted,
            "feed_version": figures.cca_feed_version,
            "claim_pending": cents(figures.cca_claim_pending),
        },
        "losses": [item.as_dict() for item in available],
        "payments": [payment.as_dict() for payment in payments],
        "rates": {
            "CA": [federal_small.as_dict(), federal_general.as_dict()],
            **{
                province: [small.as_dict(), general.as_dict()]
                for province, (small, general) in provincial_rates.items()
            },
        },
    }
    steps = {
        "year": dates.as_dict(),
        "income": income.as_dict(),
        "loss": loss.as_dict(),
        "federal": federal.as_dict(),
        "provincial": provincial.as_dict(),
        "balance": balance.as_dict(),
        "instalments": instalments.as_dict(),
        "warnings": warnings,
    }
    return Result(
        dates=dates,
        inputs=inputs,
        steps=steps,
        net_income_for_tax=income.net_income_for_tax,
        taxable_income=taxable,
        federal_tax=federal.total,
        provincial_tax=provincial.total,
        total_tax=balance.total_tax,
        paid=balance.paid,
        balance=balance.balance,
        loss_created=loss.loss_created,
        loss_allocation=loss.allocation,
        cca_feed_version=figures.cca_feed_version,
    )


__all__ = ["ComputationRefused", "Result", "YearDates", "gather", "year_dates"]
