"""R-01-T01 — ``Currency`` (ISO 4217 seed), ``OrgCurrency`` and the rate models.

Acceptance: the ISO list is seeded; an organisation's rate is unique per (organisation, date,
pair, source); rates are above zero and between two different currencies; the organisation tables
have row-level security and are scoped to their organisation.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from numo9.contacts.validators import ISO_4217
from numo9.currencies.models import Currency, ExchangeRate, FeedRate, OrgCurrency, RateSource
from numo9.tenancy.context import TenantContextMissing, org_context
from numo9.tenancy.models import Organisation
from tests.item_helpers import rls_flags

pytestmark = pytest.mark.django_db

DAY = dt.date(2026, 11, 3)


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def rate(org: Organisation, **fields: object) -> ExchangeRate:
    values: dict[str, object] = {
        "date": DAY,
        "from_currency": "USD",
        "to_currency": "CAD",
        "rate": Decimal("1.3684"),
        "reason": "Bank statement rate",
    }
    values.update(fields)
    with org_context(org):
        made = ExchangeRate(organisation=org, **values)
        made.save()
        return made


def test_iso_list_is_seeded_with_decimals() -> None:
    codes = set(Currency.objects.values_list("code", flat=True))
    assert codes == set(ISO_4217)
    assert Currency.objects.get(code="CAD").name == "Canadian Dollar"
    assert Currency.objects.get(code="CAD").name_fr == "dollar canadien"
    assert Currency.objects.get(code="JPY").minor_units == 0
    assert Currency.objects.get(code="KWD").minor_units == 3
    assert Currency.objects.get(code="USD").minor_units == 2


def test_currency_code_must_be_iso_shape() -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        Currency.objects.create(code="us1", name="Bad")


def test_org_tables_have_row_level_security() -> None:
    assert rls_flags("currencies_orgcurrency") == (True, True)
    assert rls_flags("currencies_exchangerate") == (True, True)


def test_exchange_rate_unique_per_org_date_pair_source(org: Organisation) -> None:
    rate(org)
    with pytest.raises(IntegrityError), transaction.atomic():
        rate(org)
    # Another source, another date or another organisation is a different row.
    rate(org, source=RateSource.IMPORT)
    rate(org, date=DAY + dt.timedelta(days=1))
    other = Organisation.objects.create(name="Other Co.")
    rate(other)


def test_deleted_rate_frees_the_day(org: Organisation) -> None:
    first = rate(org)
    with org_context(org):
        first.soft_delete()
    rate(org)


@pytest.mark.parametrize("value", [Decimal("0"), Decimal("-1.2")])
def test_rate_must_be_positive(org: Organisation, value: Decimal) -> None:
    with org_context(org):
        row = ExchangeRate(
            organisation=org, date=DAY, from_currency="USD", to_currency="CAD", rate=value
        )
        with pytest.raises(ValidationError) as error:
            row.full_clean()
    assert "currencies.rate.not_positive" in str(error.value.error_dict["rate"][0].code)
    with pytest.raises(IntegrityError), transaction.atomic():
        rate(org, rate=value)


def test_rate_needs_two_currencies(org: Organisation) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        rate(org, from_currency="CAD")


def test_feed_rate_one_per_provider_day_currency() -> None:
    FeedRate.objects.create(date=DAY, currency="USD", rate=Decimal("1.3684"))
    with pytest.raises(IntegrityError), transaction.atomic():
        FeedRate.objects.create(date=DAY, currency="USD", rate=Decimal("1.37"))
    FeedRate.objects.create(date=DAY, currency="USD", rate=Decimal("1.37"), provider="other")


def test_org_currency_one_per_org_and_not_the_base(org: Organisation) -> None:
    with org_context(org):
        OrgCurrency(organisation=org, currency="USD").save()
        with pytest.raises(IntegrityError), transaction.atomic():
            OrgCurrency(organisation=org, currency="USD").save()
        base = OrgCurrency(organisation=org, currency="CAD")
        with pytest.raises(ValidationError) as error:
            base.full_clean()
    assert error.value.error_dict["currency"][0].code == "currencies.currency.is_base"


def test_org_rows_are_scoped(org: Organisation) -> None:
    rate(org)
    other = Organisation.objects.create(name="Other Co.")
    with org_context(other):
        assert ExchangeRate.objects.count() == 0
    with pytest.raises(TenantContextMissing):
        ExchangeRate.objects.count()
