"""T-01-T42 — loaders: items with their opening stock (H-01 / H-04) and fixed assets with the
accepted CCA classes, opening accumulated depreciation and UCC by class (I-01 / I-03):
inventory valuation = GL inventory; register = the chart's fixed-asset balances."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.assets.cca_models import CCAPool
from numo9.assets.models import FixedAsset
from numo9.inventory.tieout import tieout
from numo9.items.models import Item
from numo9.ledger.models import Account, JournalLine
from numo9.tenancy.context import org_context
from tests.xero_dataset import Dataset
from tests.xero_import_helpers import (
    bytes_batch,
    fixture_bytes,
    import_org,
    run_loaders,
)

pytestmark = pytest.mark.django_db
CHART = (
    ("1010", "Chequing", "Bank"),
    ("1500", "Inventory", "Inventory"),
    ("1710", "Furniture and Fixtures", "Fixed Asset"),
    ("1711", "Accumulated Depreciation - Furniture and Fixtures", "Fixed Asset"),
    ("1720", "Computer Equipment", "Fixed Asset"),
    ("1721", "Accumulated Depreciation - Computer Equipment", "Fixed Asset"),
    ("1730", "Vehicles", "Fixed Asset"),
    ("1731", "Accumulated Depreciation - Vehicles", "Fixed Asset"),
    ("1840", "Software", "Fixed Asset"),
    ("1841", "Accumulated Amortization - Software", "Fixed Asset"),
    ("3000", "Common Shares", "Equity"),
    ("960", "Retained Earnings", "Equity"),
    ("4010", "Service Revenue", "Revenue"),
    ("4020", "Sales", "Revenue"),
    ("5000", "Cost of Goods Sold", "Direct Costs"),
    ("5010", "Purchases", "Direct Costs"),
    ("5800", "Depreciation", "Depreciation"),
    ("5810", "Amortization", "Depreciation"),
)
OPENING = {
    "1500": "2180.00",
    "1710": "5550.00",
    "1711": "-1476.00",
    "1720": "1899.00",
    "1730": "100500.00",
    "1731": "-5775.00",
    "1840": "2400.00",
    "1841": "-1000.00",
}


def files() -> list[tuple[str, str, bytes]]:
    rows = [
        [
            "*Code",
            "*Name",
            "*Type",
            "*Tax Code",
            "Description",
            "Dashboard",
            "Expense Claims",
            "Enable Payments",
            "Balance",
            "Status",
        ]
    ]
    rows += [[c, n, t, "Tax Exempt (0%)", "", "", "", "", "", "ACTIVE"] for c, n, t in CHART]
    names = {c: n for c, n, _t in CHART}
    kinds = {c: t for c, _n, t in CHART}
    balances = {k: Decimal(v) for k, v in OPENING.items()}
    balances["3000"] = -sum(balances.values(), Decimal(0))
    tb: list[list[object]] = [
        ["Account Code", "Account", "Account Type", "Debit - YTD", "Credit - YTD"]
    ]
    for code, amount in sorted(balances.items()):
        tb.append(
            [
                code,
                names[code],
                kinds[code],
                amount if amount > 0 else "",
                -amount if amount < 0 else "",
            ]
        )
    total = sum((v for v in balances.values() if v > 0), Decimal(0))
    tb.append(["", "Total", "", total, total])
    return [
        ("chart_of_accounts", "chart.csv", Dataset._csv(rows)),
        (
            "trial_balance",
            "tb.csv",
            Dataset._csv(tb, ("Trial Balance", "Northbay", "As at 30 June 2026")),
        ),
        ("items", "items.csv", fixture_bytes("items", "sample_items.csv")),
        ("fixed_assets", "assets.csv", fixture_bytes("fixed_assets", "sample_fixed_assets.csv")),
    ]


def test_items_opening_stock_and_fixed_assets() -> None:
    from numo9.xero_import.decisions import decide
    from numo9.xero_import.models import Decision, MappingDecision
    from numo9.xero_import.review import build_decisions

    org = import_org("Northbay Trail Outfitters")
    batch = bytes_batch(org, files())
    with org_context(org):
        build_decisions(batch)
        for decision in MappingDecision.objects.filter(batch=batch, decision=Decision.PENDING):
            decide(decision, Decision.ACCEPTED)
    reports = run_loaders(batch)
    for name in ("chart_of_accounts", "items", "opening_balances", "opening_post", "fixed_assets"):
        assert reports[name].counts["reject"] == 0, (name, reports[name].rejects)
    assert reports["items"].totals["opening_stock_value"] == "2180.00"
    with org_context(org):
        items = {i.code: i for i in Item.objects.all()}
        assert set(items) == {"TENT-2P", "PACK-45L", "FIT-SVC", "STOVE-1"}
        assert items["TENT-2P"].type == "tracked" and items["FIT-SVC"].type == "service"
        assert items["STOVE-1"].status == "archived"
        # Inventory valuation = GL inventory (the opening stock posted nothing).
        day = dt.date(2026, 7, 1)
        for row in tieout(org, day):
            assert row.difference == Decimal(0), row
        inventory = Account.objects.get(code="1500")
        gl = sum(
            (ln.debit - ln.credit for ln in JournalLine.objects.filter(account=inventory)),
            Decimal(0),
        )
        assert gl == Decimal("2180.00")
        # Register = the chart's fixed-asset balances, per account.
        assets = FixedAsset.objects.all()
        assert assets.count() == 6
        for code in ("1710", "1720", "1730", "1840"):
            cost = sum(
                (a.cost for a in assets if a.asset_type.cost_account.code == code), Decimal(0)
            )
            assert cost == Decimal(OPENING[code]), code
        accumulated = sum((a.opening_accum_dep for a in assets), Decimal(0))
        assert accumulated == Decimal("1476.00") + Decimal("5775.00") + Decimal("1000.00")
        pools = {p.class_no: p.opening_ucc for p in CCAPool.objects.all()}
        assert pools and all(p.opening_source == "entered" for p in CCAPool.objects.all())
        assert set(pools) == set(reports["fixed_assets"].totals["ucc_by_class"])
    again = run_loaders(batch, "items", "fixed_assets")
    assert again["items"].counts["create"] == 0 and again["fixed_assets"].counts["create"] == 0
    with org_context(org):
        assert sum((row.valuation for row in tieout(org)), Decimal(0)) == Decimal("2180.00")
