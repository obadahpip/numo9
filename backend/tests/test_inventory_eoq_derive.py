"""H-11-T08: EOQ parameter derivation — D from the H-10 velocity × 365, σ_d from H-10, L from the
preferred supplier (else the organisation default, flagged; the parameters' own value wins), H from
% × current unit cost; values match tests/fixtures/inventory/eoq/derivation.yaml."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from numo9.inventory.eoq_derive import derive, derive_and_store, settings_of
from numo9.inventory.models import DemandSource, EoqParameters, HoldingMode, MovementType
from numo9.items.models import ItemSupplier
from numo9.tenancy.context import org_context
from tests.contact_helpers import contact
from tests.movement_helpers import move, movement_books, sell

pytestmark = pytest.mark.django_db
D = Decimal
FIXTURE = yaml.safe_load(
    (Path(__file__).parent / "fixtures/inventory/eoq/derivation.yaml").read_text()
)
AS_AT = dt.date.fromisoformat(FIXTURE["as_at"])


@pytest.fixture
def books() -> dict[str, Any]:
    books = movement_books()
    move(books, dt.date(2026, 9, 1), ("chair", "main", "100", MovementType.RECEIPT))
    move(books, dt.date(2026, 9, 1), ("chair", "store", "40", MovementType.RECEIPT))
    sell(books, "chair", "main", dt.date(2026, 10, 5), "10")
    sell(books, "chair", "main", dt.date(2026, 11, 10), "8")
    sell(books, "chair", "store", dt.date(2026, 10, 20), "9")
    found = settings_of(books["org"])
    found.derive_window = FIXTURE["window"]
    with org_context(books["org"]):
        found.save()
    return books


def supplier_link(books: dict[str, Any], lead: int | None) -> ItemSupplier:
    cedar = contact(books["org"], "Cedar Supply Co.", roles=["supplier"])
    with org_context(books["org"]):
        link = ItemSupplier(
            organisation=books["org"], item=books["chair"], supplier=cedar, preferred=True,
            currency="CAD", lead_time_days=lead,
        )  # fmt: skip
        link.save()
        return link


def test_demand_sigma_lead_time_and_holding_match_the_fixture(books: dict[str, Any]) -> None:
    org, chair = books["org"], books["chair"]
    main = derive(org, chair, books["main"], as_at=AS_AT)
    assert main.demand.daily == D(FIXTURE["main"]["velocity"])
    assert main.demand.annual == D(FIXTURE["main"]["annual_demand"])
    assert main.demand.sigma == D(FIXTURE["main"]["sigma"])
    assert (main.demand.days, main.demand.window, main.demand.insufficient) == (90, 90, False)
    assert (main.lead_time_days, main.lead_time_source) == (
        FIXTURE["lead_time"]["default"],
        "default",
    )
    assert main.unit_cost == D(FIXTURE["holding"]["unit_cost"]) and main.cost_source == "costing"
    assert main.holding_cost == D(FIXTURE["holding"]["default_25"])
    assert main.holding_source == "default_percent"
    assert (main.ordering_cost, main.ordering_source) == (None, "none")

    store = derive(org, chair, books["store"], as_at=AS_AT)
    assert store.demand.daily == D(FIXTURE["store"]["velocity"])
    assert store.demand.sigma == D(FIXTURE["store"]["sigma"])

    every = derive(org, chair, None, as_at=AS_AT)
    assert every.demand.daily == D(FIXTURE["every_location"]["velocity"])
    assert every.demand.annual == D(FIXTURE["every_location"]["annual_demand"])
    assert every.demand.sigma == D(FIXTURE["every_location"]["sigma"])


def test_lead_time_and_holding_sources(books: dict[str, Any]) -> None:
    org, chair = books["org"], books["chair"]
    supplier_link(books, FIXTURE["lead_time"]["supplier"])
    with org_context(org):
        params = EoqParameters(
            organisation=org, item=chair, holding_cost=D(20), ordering_cost=D(50)
        )
        params.save()
    found = derive(org, chair, books["main"], params=params, as_at=AS_AT)
    assert (found.lead_time_days, found.lead_time_source) == (9, "supplier")
    assert found.holding_cost == D(FIXTURE["holding"]["percent_20"]) and found.holding_pct == 20
    assert (found.ordering_cost, found.ordering_source) == (D(50), "parameters")
    params.lead_time_days = FIXTURE["lead_time"]["parameters"]
    params.holding_mode, params.holding_cost = HoldingMode.AMOUNT, D("2.5")
    found = derive(org, chair, books["main"], params=params, as_at=AS_AT)
    assert (found.lead_time_days, found.lead_time_source) == (5, "parameters")
    assert (found.holding_cost, found.holding_source) == (D(FIXTURE["holding"]["amount"]), "amount")


def test_store_writes_derived_values_and_no_sales_gives_zero(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        params = EoqParameters(organisation=org, item=books["chair"], location=books["main"])
        params.save()
        derive_and_store(params, as_at=AS_AT)
        params.refresh_from_db()
    assert params.demand_source == DemandSource.DERIVED and params.derived_at is not None
    assert params.annual_demand == D("73.0000") and params.demand_sigma == D("1.3425")
    assert params.derivation["window"] == 90 and params.derivation["velocity"] == "0.2000"
    quiet = derive(org, books["lamp"], books["main"], as_at=AS_AT)
    assert (quiet.demand.annual, quiet.demand.sigma) == (D(0), D(0))
    assert quiet.demand.insufficient is True
    assert quiet.unit_cost is None and quiet.holding_cost is None  # no cost, no price
