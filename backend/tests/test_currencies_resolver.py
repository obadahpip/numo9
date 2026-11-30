"""R-01-T04 — rate resolver: document date → override → feed → prior business day.

Acceptance: the fixture picks the correct rate; a property test over random rate sets checks the
precedence (override beats import beats feed on a day; the latest earlier day with a rate when
the document date has none).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.currencies.models import ExchangeRate, FeedRate, RateSource
from numo9.currencies.rates import FALLBACK_DAYS, RateMissing, resolve_rate
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db

MON = dt.date(2026, 11, 2)  # Monday
FRI = dt.date(2026, 10, 30)
SAT = dt.date(2026, 10, 31)


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def feed(day: dt.date, code: str, rate: str) -> None:
    FeedRate.objects.create(date=day, currency=code, rate=Decimal(rate))


def own(org: Organisation, day: dt.date, rate: str, **fields: object) -> None:
    values: dict[str, object] = {"from_currency": "USD", "to_currency": "CAD", "reason": "test"}
    values.update(fields)
    with org_context(org):
        ExchangeRate(organisation=org, date=day, rate=Decimal(rate), **values).save()


def test_same_currency_is_one(org: Organisation) -> None:
    resolved = resolve_rate(org, "CAD", MON)
    assert (resolved.rate, resolved.source, resolved.to_currency) == (Decimal(1), "identity", "CAD")


def test_feed_rate_of_the_document_date(org: Organisation) -> None:
    feed(MON, "USD", "1.3695")
    resolved = resolve_rate(org, "usd", MON)
    assert resolved.rate == Decimal("1.3695") and resolved.source == "feed"
    assert resolved.provider == "boc" and not resolved.is_fallback


def test_override_beats_import_beats_feed(org: Organisation) -> None:
    feed(MON, "USD", "1.3695")
    own(org, MON, "1.3600", source=RateSource.IMPORT)
    assert resolve_rate(org, "USD", MON).source == "import"
    own(org, MON, "1.3500")
    resolved = resolve_rate(org, "USD", MON)
    assert (resolved.rate, resolved.source) == (Decimal("1.35"), "manual")


def test_other_organisation_override_is_ignored(org: Organisation) -> None:
    feed(MON, "USD", "1.3695")
    own(Organisation.objects.create(name="Other"), MON, "1.2000")
    assert resolve_rate(org, "USD", MON).rate == Decimal("1.3695")


def test_weekend_uses_prior_business_day(org: Organisation) -> None:
    feed(FRI, "USD", "1.3702")
    resolved = resolve_rate(org, "USD", dt.date(2026, 11, 1))  # Sunday
    assert resolved.rate == Decimal("1.3702")
    assert resolved.is_fallback and resolved.rate_date == FRI


def test_inverse_and_cross_rates(org: Organisation) -> None:
    feed(MON, "USD", "1.25")
    feed(MON, "EUR", "1.50")
    assert resolve_rate(org, "CAD", MON, "USD").rate == Decimal("0.8")
    assert resolve_rate(org, "EUR", MON, "USD").rate == Decimal("1.2")
    own(org, MON, "1.3333333333")
    # A manual USD → CAD rate answers CAD → USD inverted.
    assert resolve_rate(org, "CAD", MON, "USD").rate == Decimal("0.7500000000")


def test_cross_rate_needs_both_currencies_on_the_same_day(org: Organisation) -> None:
    feed(FRI, "USD", "1.25")
    feed(FRI, "EUR", "1.50")
    feed(MON, "EUR", "1.55")  # no USD on Monday
    resolved = resolve_rate(org, "EUR", MON, "USD")
    assert resolved.rate_date == FRI and resolved.rate == Decimal("1.2")


def test_missing_rate_is_refused_with_a_message(org: Organisation) -> None:
    feed(MON - dt.timedelta(days=FALLBACK_DAYS + 1), "USD", "1.3")
    with pytest.raises(RateMissing) as error:
        resolve_rate(org, "USD", MON)
    assert error.value.code == "currencies.rate.missing"
    assert "Enter the rate" in str(error.value.messages[0])


# ---- property: precedence over random rate sets --------------------------------------------

DAYS = st.integers(min_value=0, max_value=FALLBACK_DAYS + 3)
RATES = st.decimals(min_value=Decimal("0.5"), max_value=Decimal("2"), places=4)


@settings(
    max_examples=40,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(
    feeds=st.dictionaries(DAYS, RATES, max_size=6),
    manuals=st.dictionaries(DAYS, RATES, max_size=4),
    imports=st.dictionaries(DAYS, RATES, max_size=4),
)
def test_precedence_invariant(
    org: Organisation,
    feeds: dict[int, Decimal],
    manuals: dict[int, Decimal],
    imports: dict[int, Decimal],
) -> None:
    """Day offsets count back from the document date (0 = the date itself)."""
    FeedRate.objects.all().delete()
    with org_context(org):
        ExchangeRate.objects.all().delete()
    for back, value in feeds.items():
        feed(MON - dt.timedelta(days=back), "USD", str(value))
    for back, value in manuals.items():
        own(org, MON - dt.timedelta(days=back), str(value))
    for back, value in imports.items():
        own(org, MON - dt.timedelta(days=back), str(value), source=RateSource.IMPORT)

    expected = None
    for back in range(FALLBACK_DAYS + 1):
        for source, table in (("manual", manuals), ("import", imports), ("feed", feeds)):
            if back in table:
                expected = (back, source, table[back])
                break
        if expected:
            break
    if expected is None:
        with pytest.raises(RateMissing):
            resolve_rate(org, "USD", MON)
        return
    resolved = resolve_rate(org, "USD", MON)
    back, source, value = expected
    assert resolved.rate_date == MON - dt.timedelta(days=back)
    assert resolved.source == source and resolved.rate == value
