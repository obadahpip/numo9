"""O-01-T05 — ``ServiceCatalogService``: create / update / archive, prices, ``price_on(date)``.

Acceptance: ``price_on`` returns the right row across boundaries (Hypothesis over dates); an
invalid tax code raises; amounts ≥ 0; archived services are not purchasable; a practice that
isn't GST/HST-registered gets its tax code forced out of scope with a warning.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.practice import catalogue
from numo9.practice.catalogue import (
    NOT_REGISTERED,
    OUT_OF_SCOPE,
    archive_service,
    create_service,
    ensure_purchasable,
    is_purchasable,
    next_price,
    price_on,
    remove_price,
    schedule_price,
    unarchive_service,
    update_service,
)
from numo9.practice.models import Service, ServicePrice
from tests.practice_helpers import registered_books
from tests.workspace_helpers import practice, user

pytestmark = pytest.mark.django_db

D = dt.date
TODAY = D(2026, 12, 6)


@pytest.fixture(autouse=True)
def _today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(catalogue, "today", lambda: TODAY)


def _codes(error: ValidationError) -> dict[str, str]:
    return {field: errors[0].code or "" for field, errors in error.error_dict.items()}


def _create(firm: Any, **fields: Any) -> catalogue.Saved:
    values: dict[str, Any] = {
        "name": "Monthly bookkeeping",
        "code": "SVC-001",
        "billing_type": "monthly",
        "default_tax_code": "sales.ON.standard",
        "price": "350.00",
    }
    values.update(fields)
    return create_service(firm, **values)


@pytest.fixture
def firm() -> Any:
    admin = user("oa@lakeview.ca")
    created = practice("Lakeview CPA", admin)
    registered_books(created)
    return created


def test_create_with_first_price_from_today(firm: Any) -> None:
    saved = _create(firm, price="1,234.5")
    assert saved.warnings == []
    assert saved.service.default_tax_code == "sales.ON.standard"
    row = price_on(saved.service, TODAY)
    assert row is not None and row.amount == Decimal("1234.50") and row.effective_to is None
    assert price_on(saved.service, TODAY - dt.timedelta(days=1)) is None


def test_invalid_tax_codes_raise(firm: Any) -> None:
    with pytest.raises(ValidationError) as refused:
        _create(firm, default_tax_code="purchase.ON.standard")
    assert _codes(refused.value) == {"default_tax_code": "practice.service.tax_code_side"}
    with pytest.raises(ValidationError) as refused:
        _create(firm, default_tax_code="sales.XX.standard")
    assert _codes(refused.value) == {"default_tax_code": "practice.service.tax_code"}
    assert not Service.objects.for_practice(firm).exists()


def test_not_registered_practice_is_forced_out_of_scope_with_a_warning() -> None:
    firm = practice("Small Books Co.")
    registered_books(firm, rt=False)
    saved = _create(firm)
    assert saved.service.default_tax_code == OUT_OF_SCOPE
    assert saved.warnings == [NOT_REGISTERED]
    bare = practice("No Books Yet")  # no billing organisation at all
    assert _create(bare).service.default_tax_code == OUT_OF_SCOPE


def test_amount_must_be_zero_or_more(firm: Any) -> None:
    for bad in ("-1", "abc"):
        with pytest.raises(ValidationError) as refused:
            _create(firm, price=bad)
        assert _codes(refused.value) == {"amount": "practice.price.amount"}
    assert _create(firm, code="FREE", price="0").service.pk


def test_model_rules_and_duplicate_names(firm: Any) -> None:
    with pytest.raises(ValidationError) as refused:
        _create(firm, billing_type="per_unit", unit_label="")
    assert _codes(refused.value) == {"unit_label": "practice.service.unit_required"}
    _create(firm)
    with pytest.raises(ValidationError) as refused:
        _create(firm, name="Other")  # same code
    assert _codes(refused.value) == {"code": "practice.service.code_taken"}
    again = _create(firm, code="SVC-002")
    assert again.warnings == ["practice.service.duplicate_name"]  # warned, saved


def test_update_changes_fields_not_prices(firm: Any) -> None:
    saved = _create(firm)
    updated = update_service(saved.service, name="Bookkeeping (monthly)", portal_visible=True)
    assert updated.service.name == "Bookkeeping (monthly)" and updated.service.portal_visible
    with pytest.raises(TypeError):
        update_service(saved.service, amount="1")


def test_future_price_closes_the_current_one(firm: Any) -> None:
    svc = _create(firm).service
    future = schedule_price(svc, "375.00", D(2027, 1, 1))
    current = price_on(svc, D(2026, 12, 31))
    assert current is not None and current.effective_to == D(2026, 12, 31)
    assert price_on(svc, D(2027, 1, 1)) == future
    assert next_price(svc) == future
    # Same start again: the amount changes, no new row.
    assert schedule_price(svc, "380.00", D(2027, 1, 1)).pk == future.pk
    with pytest.raises(ValidationError) as refused:
        schedule_price(svc, "360.00", D(2026, 12, 20))  # a later price exists
    assert _codes(refused.value) == {"effective_from": "practice.price.later_exists"}
    with pytest.raises(ValidationError) as refused:
        schedule_price(svc, "300.00", D(2026, 1, 1))
    assert _codes(refused.value) == {"effective_from": "practice.price.past"}
    remove_price(future)
    reopened = price_on(svc, D(2030, 1, 1))
    assert reopened is not None and reopened.amount == Decimal("350.00")
    assert reopened.effective_to is None
    with pytest.raises(ValidationError):
        remove_price(reopened)  # started already


def test_archived_services_are_not_purchasable(firm: Any) -> None:
    svc = _create(firm).service
    assert ensure_purchasable(svc).amount == Decimal("350.00")
    archive_service(svc)
    assert not is_purchasable(svc)
    with pytest.raises(ValidationError) as refused:
        ensure_purchasable(svc)
    assert refused.value.code == "practice.service.archived"
    unarchive_service(svc)
    assert is_purchasable(svc)
    assert not is_purchasable(svc, D(2020, 1, 1))  # no price then


# ---- price_on across boundaries (Hypothesis) ----------------------------------------------------

SCHEDULE = [
    (D(2025, 1, 1), D(2025, 12, 31), "300.00"),
    (D(2026, 1, 1), D(2026, 6, 30), "325.00"),
    (D(2026, 7, 1), D(2027, 2, 28), "350.00"),
    (D(2027, 3, 1), None, "375.00"),
]


@pytest.fixture
def scheduled(firm: Any) -> Service:
    svc = _create(firm, price_from=TODAY).service
    ServicePrice.objects.for_practice(firm).filter(service=svc).delete()
    for start, end, amount in SCHEDULE:
        ServicePrice(
            practice=firm,
            service=svc,
            amount=Decimal(amount),
            effective_from=start,
            effective_to=end,
        ).save()
    return svc


def _expected(day: dt.date) -> str | None:
    for start, end, amount in SCHEDULE:
        if start <= day and (end is None or day <= end):
            return amount
    return None


BOUNDARIES = [d for start, end, _ in SCHEDULE for d in (start, end) if d] + [D(2024, 12, 31)]


@settings(
    max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(
    day=st.one_of(
        st.dates(D(2024, 6, 1), D(2028, 6, 1)),
        st.sampled_from(BOUNDARIES).flatmap(
            lambda d: st.sampled_from([d - dt.timedelta(days=1), d, d + dt.timedelta(days=1)])
        ),
    )
)
def test_price_on_matches_the_schedule(scheduled: Service, day: dt.date) -> None:
    row = price_on(scheduled, day)
    expected = _expected(day)
    assert (str(row.amount) if row else None) == expected
