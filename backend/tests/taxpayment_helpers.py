"""Shared helpers of the tax-payment tests (G-09)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

D = dt.date


def obligation(org: Organisation, **fields: Any) -> Any:
    """A GST/HST obligation of 1,234.56 for Q3 2026 (fields override)."""
    from numo9.taxpayments.models import TaxObligation

    values: dict[str, Any] = {
        "organisation": org,
        "kind": "gst_hst",
        "agency": "cra",
        "program_account": "123456782RT0001",
        "label": "GST/HST — 2026-07-01 to 2026-09-30",
        "period_start": D(2026, 7, 1),
        "period_end": D(2026, 9, 30),
        "due_date": D(2026, 10, 31),
        "amount_due": Decimal("1234.56"),
        "source_type": "test",
        "natural_key": "gst_hst:test-q3",
    }
    values.update(fields)
    with org_context(org):
        row = TaxObligation(**values)
        row.save()
        return row
