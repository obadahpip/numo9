"""Shared helpers for the management pack tests (K-06)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from numo9.packs.models import PackDefinition
from numo9.tenancy.models import Organisation

YEAR = {"date_from": dt.date(2026, 1, 1), "date_to": dt.date(2026, 12, 31), "book": "accounting"}

STANDARD_SECTIONS: list[dict[str, Any]] = [
    {"key": "report", "options": {"report": "profit_and_loss"}},
    {"key": "report", "options": {"report": "balance_sheet"}},
    {"key": "report", "options": {"report": "cash_flow"}},
    {"key": "kpis"},
    {"key": "commentary", "options": {"heading": "Results", "text": "A good year.\n\nMore next."}},
    {"key": "report", "options": {"report": "aged_receivables_summary"}},
    {"key": "report", "options": {"report": "book_reconciliation"}},
]


def definition(
    org: Organisation, name: str = "Year-end pack", sections: Any = None, **fields: Any
) -> PackDefinition:
    item = PackDefinition(
        organisation=org,
        name=name,
        sections=STANDARD_SECTIONS if sections is None else sections,
        **fields,
    )
    item.full_clean()
    item.save()
    return item


def set_legal_name(org: Organisation, name: str = "Refined Interiors Inc.") -> None:
    from numo9.orgsettings.service import get_settings
    from numo9.tenancy.context import org_context

    with org_context(org):
        settings = get_settings(org)
        settings.legal_name = name
        settings.save()
