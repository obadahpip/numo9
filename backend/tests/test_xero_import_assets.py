"""T-01-T23 — fixed-asset mapper: every asset has a CCA class suggestion with its reason
(furniture → 8, computers → 50, vans → 10, a car over the prescribed limit → 10.1 capped,
software → 12), book method and accounts mapped, UCC opening derived; register cost vs the
chart's fixed-asset balances — the difference listed."""

from __future__ import annotations

from decimal import Decimal

import pytest

from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.xero_import.mappers.assets import map_asset, propose_assets, reconcile, suggest_class
from numo9.xero_import.mappers.coa import map_chart
from numo9.xero_import.mappers.retype import apply_rules
from numo9.xero_import.models import MappingDecision
from tests.xero_import_helpers import fixture_batch, parsed_fixture

MAPPINGS = apply_rules(map_chart(parsed_fixture("chart_of_accounts")))
ASSETS = [map_asset(row, MAPPINGS) for row in parsed_fixture("fixed_assets")]
BY_NUMBER = {a.number: a for a in ASSETS}


def test_each_asset_has_a_class_and_a_reason() -> None:
    classes = {a.number: (a.cca_class, a.cca_rate) for a in ASSETS}
    assert classes == {
        "FA-0001": ("8", "20"),
        "FA-0002": ("8", "20"),
        "FA-0003": ("50", "55"),
        "FA-0004": ("10", "30"),
        "FA-0005": ("10.1", "30"),
        "FA-0006": ("12", "100"),
    }
    assert all(a.reasons for a in ASSETS)
    car = BY_NUMBER["FA-0005"]
    assert (car.cost, car.capital_cost) == ("62000.00", "39000.00")  # 2026 limit
    assert "prescribed limit" in " ".join(car.reasons)


def test_book_values_accounts_and_ucc() -> None:
    shelving = BY_NUMBER["FA-0001"]
    assert (shelving.in_service, shelving.method, shelving.rate) == ("2024-03-14", "db", "20")
    assert (shelving.asset_account, shelving.accumulated_account, shelving.expense_account) == (
        "1710",
        "1711",
        "5800",
    )
    assert (shelving.ucc_opening, shelving.ucc_derived) == ("2814.00", True)
    licence = BY_NUMBER["FA-0006"]
    assert (licence.method, licence.life_years, licence.asset_account) == ("sl", "3", "1840")
    assert suggest_class("Plot of land") == "" and suggest_class("Warehouse") == "1"
    assert suggest_class("Thing", "Leasehold Improvements") == "13"


def test_register_vs_chart_difference_listed() -> None:
    register, chart, differences = reconcile(ASSETS, MAPPINGS)
    assert register == Decimal("110349.00") and chart == Decimal("0")
    assert {d.account: d.difference for d in differences} == {
        "1710": Decimal("5550.00"),
        "1720": Decimal("1899.00"),
        "1730": Decimal("100500.00"),
        "1840": Decimal("2400.00"),
    }


@pytest.mark.django_db
def test_decisions() -> None:
    org = Organisation.objects.create(name="Northbay Trail Outfitters")
    batch = fixture_batch(org, {"fixed_assets": None})
    with org_context(org):
        proposals, differences = propose_assets(batch, MAPPINGS)
        assert len(proposals) == MappingDecision.objects.filter(kind="asset").count() == 6
        assert len(differences) == 4
