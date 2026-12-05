"""Building a corporation from a G-08 compliance fixture (tests/fixtures/compliance/t2/*.yaml)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

from numo9.tenancy.context import org_context

FIXTURES = Path(__file__).parent / "fixtures" / "compliance" / "t2"


def load_cases() -> list[dict[str, Any]]:
    return [
        yaml.safe_load(path.read_text(encoding="utf-8")) for path in sorted(FIXTURES.glob("*.yaml"))
    ]


def build(case: dict[str, Any]) -> Any:
    """The fixture's organisation: chart, year end, profile, ledger, losses, instalments."""
    from numo9.assets.cca_models import LossCarryForward
    from numo9.corptax.payments import add_payment
    from numo9.orgsettings.service import get_settings

    from .asset_helpers import org_with_chart
    from .corptax_helpers import journal, profile

    corp = case["corporation"]
    org = org_with_chart(corp["name"], province=corp["province"])
    with org_context(org):
        settings = get_settings(org)
        settings.fye_month, settings.fye_day = case["fye"]
        settings.physical_province = corp["province"]
        settings.save()
    profile(
        org,
        [(p, str(v)) for p, v in corp["allocations"]],
        ccpc=corp["ccpc"],
        business_limit_share=corp["business_limit_share"],
        business_limit_reduction=corp["business_limit_reduction"],
        first_tax_year_start=(
            dt.date.fromisoformat(corp["first_tax_year_start"])
            if corp.get("first_tax_year_start")
            else None
        ),
    )
    for entry in case.get("journals", []):
        fields = {"journal_type": entry["journal_type"]} if entry.get("journal_type") else {}
        journal(
            org,
            [tuple(str(x) for x in line) for line in entry["lines"]],  # type: ignore[misc]
            date=dt.date.fromisoformat(entry["date"]),
            narration=entry["narration"],
            **fields,
        )
    with org_context(org):
        for year, amount in case.get("losses", []):
            LossCarryForward(
                organisation=org, tax_year=int(year), amount_created=Decimal(amount)
            ).save()
    for day, amount in case.get("instalments", []):
        add_payment(
            org,
            case["tax_year"],
            paid_on=dt.date.fromisoformat(day),
            amount=Decimal(amount),
        )
    return org


def check(case: dict[str, Any], version: Any) -> None:
    """Every expected figure of the case against a computed version's steps (keys present only)."""
    expected = case["expected"]
    steps = version.steps
    found: dict[str, Any] = {
        "year_days": steps["year"]["days"],
        "accounting_net_income": steps["income"]["accounting_net_income"],
        "additions": {a["key"]: a["amount"] for a in steps["income"]["additions"]},
        "deductions": {a["key"]: a["amount"] for a in steps["income"]["deductions"]},
        "net_income_for_tax": steps["income"]["net_income_for_tax"],
        "loss_maximum": steps["loss"]["maximum"],
        "loss_applied": steps["loss"]["applied"],
        "loss_created": steps["loss"]["loss_created"],
        "allocation": [[a["loss_year"], a["amount"]] for a in steps["loss"]["allocation"]],
        "expired": [e["loss_year"] for e in steps["loss"]["expired"]],
        "taxable_income": steps["loss"]["taxable_income"],
        "business_limit": steps["federal"]["business_limit"],
        "federal_small_business": steps["federal"]["small_business"]["tax"],
        "federal_general": steps["federal"]["general"]["tax"],
        "federal_tax": steps["federal"]["total"],
        "provincial": {p["province"]: p["total"] for p in steps["provincial"]["provinces"]},
        "allocated": {
            p["province"]: p["allocated_income"] for p in steps["provincial"]["provinces"]
        },
        "total_tax": steps["balance"]["total_tax"],
        "paid": steps["balance"]["paid"],
        "balance": steps["balance"]["balance"],
        "due_date": steps["balance"]["due_date"],
        "instalments": steps["instalments"]["frequency"],
        "instalment_schedule": [
            [i["due_date"], i["amount"]] for i in steps["instalments"]["schedule"]
        ],
        "instalment_count": len(steps["instalments"]["schedule"]),
        "instalment_first": (
            [
                steps["instalments"]["schedule"][0]["due_date"],
                steps["instalments"]["schedule"][0]["amount"],
            ]
            if steps["instalments"]["schedule"]
            else None
        ),
        "instalment_last": (
            [
                steps["instalments"]["schedule"][-1]["due_date"],
                steps["instalments"]["schedule"][-1]["amount"],
            ]
            if steps["instalments"]["schedule"]
            else None
        ),
    }
    for key, value in expected.items():
        if key in ("provision_posted", "loss_table_after"):
            continue
        assert found[key] == value, f"{case['name']}: {key} = {found[key]!r}, expected {value!r}"


def check_after_confirm(case: dict[str, Any], org: Any, version: Any) -> None:
    from numo9.assets.cca_models import LossCarryForward

    expected = case["expected"]
    assert version.provision_amount == Decimal(expected["provision_posted"]), case["name"]
    with org_context(org):
        for year, figures in expected.get("loss_table_after", {}).items():
            row = LossCarryForward.objects.get(tax_year=int(year))
            if "created" in figures:
                assert row.amount_created == Decimal(figures["created"]), case["name"]
            assert (row.applied, row.remaining) == (
                Decimal(figures["applied"]),
                Decimal(figures["remaining"]),
            ), (case["name"], year)
