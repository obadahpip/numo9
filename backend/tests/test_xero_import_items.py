"""T-01-T22 — item mapper: tracked items carry on-hand quantity and value equal to Xero's on the
Inventory account (auto-assigned), accounts and tax through the chart and tax mappings,
services never affect stock."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.xero_import.mappers.coa import map_chart
from numo9.xero_import.mappers.items import map_items, propose_items
from numo9.xero_import.mappers.retype import apply_rules
from numo9.xero_import.mappers.taxcodes import map_rates
from numo9.xero_import.models import MappingDecision
from tests.xero_import_helpers import fixture_batch, parsed_fixture

MAPPINGS = apply_rules(map_chart(parsed_fixture("chart_of_accounts")))
TAXES = {m.name.casefold(): m for m in map_rates(parsed_fixture("tax_rates"), "ON")}
ITEMS = parsed_fixture("items")
D = dt.date(2026, 7, 1)


def test_tracked_item_on_hand_and_value_equal_xero() -> None:
    by_code = {p.code: p for p in map_items(ITEMS, MAPPINGS, TAXES, D)}
    tent = by_code["TENT-2P"]
    assert tent.tracked and tent.inventory_account == "1500"
    assert (tent.opening_quantity, tent.opening_value, tent.unit_cost) == (
        "11",
        "1760.00",
        "160.0000",
    )
    assert (tent.sales_account, tent.cogs_account) == ("4020", "5000")
    assert (tent.sales_tax, tent.purchase_tax) == ("sales.ON.standard", "purchase.ON.standard")
    pack = by_code["PACK-45L"]
    assert pack.purchase_tax == "purchase.out_of_scope"  # imports: CBSA, not the supplier
    total = sum(Decimal(p.opening_value) for p in by_code.values() if p.tracked)
    xero = sum(
        Decimal(str(r.get("total_value") or "0")) for r in ITEMS if r.get("inventory_account")
    )
    assert total == xero == Decimal("2180.00")


def test_services_never_affect_stock_and_archived_kept() -> None:
    by_code = {p.code: p for p in map_items(ITEMS, MAPPINGS, TAXES, D)}
    service = by_code["FIT-SVC"]
    assert not service.tracked and service.opening_quantity == "0" and not service.inventory_account
    odd = map_items([{"code": "SVC", "quantity": "4", "total_value": "10.00"}], MAPPINGS, TAXES, D)[
        0
    ]
    assert odd.opening_quantity == "0" and "never carries stock" in " ".join(odd.reasons)
    assert by_code["STOVE-1"].status == "archived" and by_code["STOVE-1"].purchase_account == "5010"


def test_inventory_account_auto_assigned() -> None:
    row = {"code": "X", "inventory_account": "5010", "quantity": "2", "total_value": "8.00"}
    assert map_items([row], MAPPINGS, TAXES, D)[0].inventory_account == "1500"


@pytest.mark.django_db
def test_decisions() -> None:
    org = Organisation.objects.create(name="Northbay Trail Outfitters")
    batch = fixture_batch(org, {"items": None})
    with org_context(org):
        propose_items(batch, MAPPINGS, TAXES)
        assert MappingDecision.objects.filter(kind="item").count() == 4
