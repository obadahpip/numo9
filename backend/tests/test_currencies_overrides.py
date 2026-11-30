"""R-01-T05 — manual rate override with audit and reason.

Acceptance: an override wins over the feed for its date and is audited — the row's diff and a
``currencies.rate.overridden`` event with the replaced rate and the reason; a reason is required
(service and database); only enabled currencies; removing it returns the date to the feed.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from numo9.audit.models import AuditEvent
from numo9.currencies.models import ExchangeRate, FeedRate, OrgCurrency
from numo9.currencies.overrides import remove_manual_rate, set_manual_rate
from numo9.currencies.rates import resolve_rate
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db

DAY = dt.date(2026, 11, 3)


@pytest.fixture
def org() -> Organisation:
    made = Organisation.objects.create(name="Maple & Pine Supply Co.")
    with org_context(made):
        OrgCurrency(organisation=made, currency="USD").save()
    FeedRate.objects.create(date=DAY, currency="USD", rate=Decimal("1.3684"))
    return made


def codes(error: pytest.ExceptionInfo[ValidationError]) -> dict[str, str]:
    return {f: e[0].code or "" for f, e in error.value.error_dict.items()}


def events(org: Organisation, action: str) -> list[AuditEvent]:
    with org_context(org):
        return list(AuditEvent.objects.filter(action=action).order_by("created_at"))


def test_override_wins_and_is_audited(org: Organisation) -> None:
    row = set_manual_rate(org, "usd", DAY, "1.3600", " Rate on the bank statement ")
    assert row.reason == "Rate on the bank statement" and row.to_currency == "CAD"
    resolved = resolve_rate(org, "USD", DAY)
    assert (resolved.rate, resolved.source) == (Decimal("1.36"), "manual")
    [event] = events(org, "currencies.rate.overridden")
    assert event.changes == {"rate": ["1.3684000000", "1.3600"]}
    assert event.meta["reason"] == "Rate on the bank statement"
    assert event.meta["replaced_source"] == "feed" and event.meta["pair"] == "USD/CAD"
    assert events(org, "currencies.exchangerate.created")


def test_second_override_of_the_day_updates_it(org: Organisation) -> None:
    set_manual_rate(org, "USD", DAY, "1.36", "Bank statement")
    set_manual_rate(org, "USD", DAY, "1.355", "Corrected statement")
    with org_context(org):
        assert ExchangeRate.objects.count() == 1
    last = events(org, "currencies.rate.overridden")[-1]
    assert last.changes == {"rate": ["1.3600000000", "1.355"]}
    assert last.meta["replaced_source"] == "manual"


@pytest.mark.parametrize("reason", ["", "   "])
def test_reason_is_required(org: Organisation, reason: str) -> None:
    with pytest.raises(ValidationError) as error:
        set_manual_rate(org, "USD", DAY, "1.36", reason)
    assert codes(error) == {"reason": "currencies.rate.reason_required"}


def test_database_refuses_a_manual_rate_without_reason(org: Organisation) -> None:
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        ExchangeRate(
            organisation=org, date=DAY, from_currency="USD", to_currency="CAD", rate=Decimal(1)
        ).save()


@pytest.mark.parametrize(("value", "field"), [("0", "rate"), ("abc", "rate"), ("-2", "rate")])
def test_bad_rate(org: Organisation, value: str, field: str) -> None:
    with pytest.raises(ValidationError) as error:
        set_manual_rate(org, "USD", DAY, value, "Statement")
    assert codes(error) == {field: "currencies.rate.not_positive"}


def test_only_enabled_currencies(org: Organisation) -> None:
    with pytest.raises(ValidationError) as error:
        set_manual_rate(org, "EUR", DAY, "1.5", "Statement")
    assert codes(error) == {"from_currency": "currencies.rate.currency_not_enabled"}
    with pytest.raises(ValidationError) as error:
        set_manual_rate(org, "CAD", DAY, "1.5", "Statement")
    assert codes(error) == {"to_currency": "currencies.rate.same_currency"}


def test_remove_returns_to_the_feed(org: Organisation) -> None:
    set_manual_rate(org, "USD", DAY, "1.36", "Statement")
    remove_manual_rate(org, "USD", DAY, "Entered on the wrong day")
    assert resolve_rate(org, "USD", DAY).source == "feed"
    [event] = events(org, "currencies.rate.override_removed")
    assert event.meta["reason"] == "Entered on the wrong day"
    # The day is free for a new override.
    set_manual_rate(org, "USD", DAY, "1.37", "Statement")
    with pytest.raises(ValidationError) as error:
        remove_manual_rate(org, "USD", DAY + dt.timedelta(days=1), "Nothing there")
    assert codes(error) == {"date": "currencies.rate.no_override"}
