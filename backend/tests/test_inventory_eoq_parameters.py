"""H-11-T07: EoqParameters (item × optional location) and EoqSettings — migration applies, one
live row per item × location (empty location counts once), ranges checked in clean() with field
codes and in the database, one settings row per organisation with its defaults."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.inventory.models import (
    DemandSource,
    EoqParameters,
    EoqSettings,
    HoldingMode,
    InventoryError,
)
from numo9.tenancy.context import org_context
from tests.inventory_books import stock_books
from tests.inventory_helpers import tracked_item

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    return stock_books()


def params(books: dict[str, Any], **fields: Any) -> EoqParameters:
    with org_context(books["org"]):
        made = EoqParameters(organisation=books["org"], item=books["chair"], **fields)
        made.save()
        return made


def codes(error: InventoryError) -> dict[str, list[str]]:
    return {f: [str(e.code) for e in errs] for f, errs in error.error_dict.items()}


def test_defaults_and_one_row_per_item_and_location(books: dict[str, Any]) -> None:
    every = params(books, annual_demand=D(1200), ordering_cost=D(50), holding_cost=D(2))
    assert every.demand_source == DemandSource.MANUAL
    assert every.holding_mode == HoldingMode.PERCENT
    assert every.location is None and every.lead_time_days is None
    params(books, location=books["main"])
    params(books, location=books["store"])
    with org_context(books["org"]):
        with pytest.raises(IntegrityError), transaction.atomic():
            EoqParameters._base_manager.create(organisation=books["org"], item=books["chair"])
        with pytest.raises(IntegrityError), transaction.atomic():
            EoqParameters._base_manager.create(
                organisation=books["org"], item=books["chair"], location=books["main"]
            )
        every.soft_delete()
        params(books, annual_demand=D(10))  # a removed row frees the slot


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"annual_demand": D(-1)}, {"annual_demand": ["inventory.eoq.negative"]}),
        ({"ordering_cost": D(-1)}, {"ordering_cost": ["inventory.eoq.negative"]}),
        ({"holding_cost": D(0)}, {"holding_cost": ["inventory.eoq.holding_zero"]}),
        ({"service_level": D(100)}, {"service_level": ["inventory.eoq.service_level"]}),
        ({"service_level": D(40)}, {"service_level": ["inventory.eoq.service_level"]}),
        ({"lead_time_days": 1000}, {"lead_time_days": ["inventory.eoq.lead_time"]}),
        ({"safety_stock": D(-2)}, {"safety_stock": ["inventory.eoq.negative"]}),
    ],
)
def test_clean_refuses_out_of_range_values(
    books: dict[str, Any], fields: dict[str, Any], expected: dict[str, list[str]]
) -> None:
    with pytest.raises(InventoryError) as refused:
        params(books, **fields)
    assert codes(refused.value) == expected


def test_database_checks_hold_without_clean(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        for bad in (
            {"annual_demand": D(-1)},
            {"holding_cost": D(-1)},
            {"service_level": D("99.995")},
            {"demand_source": "guess"},
            {"lead_time_days": 731},
        ):
            with pytest.raises(IntegrityError), transaction.atomic():
                EoqParameters._base_manager.bulk_create(  # no save(): no clean()
                    [EoqParameters(organisation=books["org"], item=books["chair"], **bad)]
                )


def test_untracked_or_foreign_items_are_refused(books: dict[str, Any]) -> None:
    from numo9.items.models import ItemType

    service = tracked_item(books["org"], "SV-1", name="Delivery", type=ItemType.SERVICE)
    with pytest.raises(InventoryError) as refused, org_context(books["org"]):
        EoqParameters(organisation=books["org"], item=service).save()
    assert codes(refused.value) == {"item": ["inventory.eoq.not_tracked"]}
    from numo9.tenancy.models import Organisation

    other = tracked_item(Organisation.objects.create(name="Other Co."), "CH-100")
    with pytest.raises(InventoryError) as refused, org_context(books["org"]):
        EoqParameters(organisation=books["org"], item=other).save()
    assert codes(refused.value) == {"item": ["inventory.eoq.item"]}


def test_settings_defaults_and_one_per_organisation(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        found = EoqSettings._base_manager.create(organisation=books["org"])
        found.refresh_from_db()
        assert (found.default_lead_time_days, found.default_service_level) == (14, D("95.00"))
        assert found.default_holding_pct == D("25.00") and found.derive_window == 365
        assert found.auto_draft is False and found.digest_enabled is True
        with pytest.raises(IntegrityError), transaction.atomic():
            EoqSettings._base_manager.create(organisation=books["org"])
        with pytest.raises(IntegrityError), transaction.atomic():
            EoqSettings._base_manager.filter(pk=found.pk).update(derive_window=30)
