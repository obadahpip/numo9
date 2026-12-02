"""Tax years for the CCA claim (I-03-T02).

A corporation's tax year is its fiscal period (A-05: the organisation's year end, ``fye_month`` /
``fye_day``). Tax years are named by the **calendar year they end in** — "the tax year 2026" of
an organisation with a 31 March year end runs 1 Apr 2025 – 31 Mar 2026 (the URL of the CCA
schedule, ``/tax/cca/2026``).

A tax year is **short** when the corporation did not exist (or was not yet carrying on business)
for the whole fiscal year: its first year starts on ``first_day`` (incorporation) and ends on the
year end — 1 Jul – 31 Dec 2026 is 184 days. The CCA of a short tax year is pro-rated by
``days / 365`` (Income Tax Regulations s. 1100(3); CRA T4012 "Short tax year"): ``fraction`` is
184/365 there and exactly 1 for a full year (a 366-day year of a leap year is not short).

``TaxYear.of(organisation, year, first_day=None)`` reads the organisation's year end;
``tax_year_for(fye_month, fye_day, year, first_day=None)`` is the pure function behind it.
``prorate(amount)`` applies the fraction to an amount, half-up to the cent. The day count and
the fraction are what I-03-T09 (max CCA with short-year pro-ration) reads.
"""

from __future__ import annotations

import calendar
import datetime as dt
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

#: The denominator of the short-year pro-ration (always 365, also in leap years).
DAYS_IN_YEAR = 365
CENT = Decimal("0.01")


def _year_end(year: int, month: int, day: int) -> dt.date:
    return dt.date(year, month, min(day, calendar.monthrange(year, month)[1]))


@dataclass(frozen=True)
class TaxYear:
    """One tax year: ``start`` … ``end`` (both included); ``regular_start`` is the first day the
    fiscal year would have had in full (``start`` is later for a short first year)."""

    start: dt.date
    end: dt.date
    regular_start: dt.date

    @property
    def year(self) -> int:
        """The calendar year the tax year ends in (its name)."""
        return self.end.year

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    @property
    def is_short(self) -> bool:
        return self.start > self.regular_start

    @property
    def fraction(self) -> Fraction:
        """``days / 365`` for a short year, else 1."""
        if not self.is_short:
            return Fraction(1)
        return Fraction(min(self.days, DAYS_IN_YEAR), DAYS_IN_YEAR)

    def prorate(self, amount: Decimal) -> Decimal:
        """``amount × fraction``, half-up to the cent."""
        if not self.is_short:
            return Decimal(amount).quantize(CENT, rounding=ROUND_HALF_UP)
        value = Decimal(amount) * self.fraction.numerator / self.fraction.denominator
        return value.quantize(CENT, rounding=ROUND_HALF_UP)

    def contains(self, day: dt.date) -> bool:
        return self.start <= day <= self.end

    @classmethod
    def of(cls, organisation: Any, year: int, first_day: dt.date | None = None) -> TaxYear:
        """The organisation's tax year ending in ``year`` (module docstring)."""
        from numo9.orgsettings.service import get_settings

        settings = get_settings(organisation)
        return tax_year_for(int(settings.fye_month), int(settings.fye_day), year, first_day)


def tax_year_for(
    fye_month: int, fye_day: int, year: int, first_day: dt.date | None = None
) -> TaxYear:
    """The tax year ending in ``year`` for a year end of ``fye_month`` / ``fye_day``;
    ``first_day`` starts a short (first) year. A year end on a day the month doesn't have
    (29 February) is the month's last day, as for fiscal years (A-05)."""
    end = _year_end(year, fye_month, fye_day)
    regular_start = _year_end(year - 1, fye_month, fye_day) + dt.timedelta(days=1)
    start = regular_start
    if first_day is not None:
        if not regular_start <= first_day <= end:
            raise ValidationError(
                _(
                    "The first day of the tax year must be between %(start)s and %(end)s (the "
                    "fiscal year ending %(end)s)."
                )
                % {"start": regular_start.isoformat(), "end": end.isoformat()},
                code="tax.cca.first_day",
            )
        start = first_day
    return TaxYear(start=start, end=end, regular_start=regular_start)


__all__ = ["DAYS_IN_YEAR", "TaxYear", "tax_year_for"]
