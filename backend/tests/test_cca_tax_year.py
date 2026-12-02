"""I-03-T02 — tax years from the fiscal year end, short-year day fraction (184/365)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from fractions import Fraction

import pytest
from django.core.exceptions import ValidationError
from hypothesis import given
from hypothesis import strategies as st

from numo9.assets.tax_year import TaxYear, tax_year_for


def test_short_first_year_july_to_december_is_184_over_365() -> None:
    year = tax_year_for(12, 31, 2026, first_day=dt.date(2026, 7, 1))
    assert (year.start, year.end) == (dt.date(2026, 7, 1), dt.date(2026, 12, 31))
    assert year.days == 184 and year.is_short
    assert year.fraction == Fraction(184, 365)
    assert year.prorate(Decimal("1000.00")) == Decimal("504.11")


def test_full_year_from_the_year_end() -> None:
    december = tax_year_for(12, 31, 2026)
    assert (december.start, december.end, december.days) == (
        dt.date(2026, 1, 1),
        dt.date(2026, 12, 31),
        365,
    )
    assert not december.is_short and december.fraction == 1 and december.year == 2026
    march = tax_year_for(3, 31, 2026)
    assert (march.start, march.end) == (dt.date(2025, 4, 1), dt.date(2026, 3, 31))
    # A leap year's 366 days are a full year, not "more than a year".
    leap = tax_year_for(12, 31, 2028)
    assert leap.days == 366 and leap.fraction == 1
    assert leap.prorate(Decimal("1800.005")) == Decimal("1800.01")


def test_year_end_on_a_missing_day_is_the_month_end() -> None:
    feb = tax_year_for(2, 29, 2027)
    assert feb.end == dt.date(2027, 2, 28) and feb.start == dt.date(2026, 3, 1)
    assert tax_year_for(2, 29, 2028).end == dt.date(2028, 2, 29)


def test_first_day_outside_the_fiscal_year_is_refused() -> None:
    with pytest.raises(ValidationError) as refused:
        tax_year_for(12, 31, 2026, first_day=dt.date(2025, 12, 31))
    assert refused.value.code == "tax.cca.first_day"
    with pytest.raises(ValidationError):
        tax_year_for(12, 31, 2026, first_day=dt.date(2027, 1, 1))
    # The regular first day is allowed and is not a short year.
    assert not tax_year_for(12, 31, 2026, first_day=dt.date(2026, 1, 1)).is_short


@given(
    month=st.integers(1, 12),
    day=st.integers(1, 31),
    year=st.integers(2000, 2100),
    offset=st.integers(0, 400),
)
def test_fraction_is_days_over_365_and_never_above_one(
    month: int, day: int, year: int, offset: int
) -> None:
    full = tax_year_for(month, day, year)
    first = min(full.start + dt.timedelta(days=offset), full.end)
    short = tax_year_for(month, day, year, first_day=first)
    assert short.end == full.end and short.days == (full.end - first).days + 1
    assert 0 < short.fraction <= 1
    if short.is_short:
        assert short.fraction == Fraction(short.days, 365)
    # Consecutive tax years touch: the next one starts the day after.
    assert tax_year_for(month, day, year + 1).start == full.end + dt.timedelta(days=1)


@pytest.mark.django_db
def test_of_reads_the_organisation_year_end() -> None:
    from numo9.orgsettings.service import get_settings
    from numo9.tenancy.context import org_context
    from numo9.tenancy.models import Organisation

    org = Organisation.objects.create(name="Short Year Ltd.")
    with org_context(org):
        settings = get_settings(org)
        settings.fye_month, settings.fye_day = 6, 30
        settings.save()
    year = TaxYear.of(org, 2027)
    assert (year.start, year.end) == (dt.date(2026, 7, 1), dt.date(2027, 6, 30))
    first = TaxYear.of(org, 2027, first_day=dt.date(2027, 1, 1))
    assert first.days == 181 and first.fraction == Fraction(181, 365)
