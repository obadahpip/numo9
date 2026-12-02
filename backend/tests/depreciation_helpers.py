"""Helpers for the depreciation-run tests (I-02): registered assets with complete books."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.tenancy.models import Organisation

from .asset_helpers import fixed_asset


def registered_asset(org: Organisation, type_: Any = None, **values: Any) -> Any:
    """A registered asset (default: Furniture, 10,000.00 straight-line over 84 months from
    1 Jul 2026, CCA class 8)."""
    from numo9.assets.models import class_on

    in_service = values.get("in_service_date", dt.date(2026, 7, 1))
    fields: dict[str, Any] = {
        "status": "registered",
        "cca_class": class_on(values.pop("cca_class_no", "8"), in_service),
        "purchase_date": values.get("purchase_date", in_service),
        **values,
    }
    return fixed_asset(org, type_, **fields)


def db_asset(org: Organisation, type_: Any = None, **values: Any) -> Any:
    """A registered declining-balance asset (20 %, 10,000.00 from 1 Jul 2026)."""
    fields: dict[str, Any] = {
        "name": "Delivery van",
        "book_method": "db",
        "book_rate": Decimal("20"),
        "useful_life_months": None,
        **values,
    }
    return registered_asset(org, type_, **fields)


def recorded_run(org: Organisation, period_end: dt.date, preview: Any) -> Any:
    """A posted run holding ``preview``'s lines, written directly (no journal posting): the
    starting point of the next preview in the preview tests (I-02-T05)."""
    from numo9.assets.models import DepreciationLine, DepreciationRun
    from numo9.tenancy.context import org_context

    from .asset_helpers import posted_journal

    entry = posted_journal(org, [("6500", "1.00", "0"), ("1621", "0", "1.00")], date=period_end)
    with org_context(org):
        run = DepreciationRun(
            organisation=org,
            period_end=period_end,
            status="posted",
            journal=entry,
            total=preview.total,
            asset_count=len(preview.lines),
        )
        run.save()
        DepreciationLine.objects.bulk_create(
            DepreciationLine(
                organisation=org,
                run=run,
                asset_id=line.asset_id,
                asset_type_id=line.asset_type_id,
                method=line.method,
                period_start=line.period_start,
                period_end=line.period_end,
                months=line.months,
                opening_accumulated=line.opening_accumulated,
                amount=line.amount,
                closing_accumulated=line.closing_accumulated,
                closing_nbv=line.closing_nbv,
                year_opening_accumulated=line.year_opening_accumulated,
            )
            for line in preview.lines
        )
    return run


def lock(org: Organisation, day: dt.date, module: str = "gl", level: str = "everyone") -> Any:
    """A lock date of ``module`` at ``level`` (A-05)."""
    from numo9.orgsettings.models import LockDate
    from numo9.tenancy.context import org_context

    with org_context(org):
        row = LockDate(organisation=org, module=module, level=level, date=day)
        row.save()
        return row
