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
