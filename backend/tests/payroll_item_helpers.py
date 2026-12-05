"""Shared helpers of the N-03 pay item tests."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.payroll.item_seed import ensure_system_item_types
from numo9.payroll.models import PayItemType, WorkerPayItem
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation


def system_types(org: Organisation) -> dict[str, PayItemType]:
    """The organisation's system types by code (seeded on first call)."""
    ensure_system_item_types(org)
    with org_context(org):
        return {t.code: t for t in PayItemType.objects.filter(deleted_at__isnull=True)}


def assign(org: Organisation, worker: Any, code: str, **fields: Any) -> WorkerPayItem:
    """A saved ``WorkerPayItem`` of the system type ``code`` (from 2026-01-01 by default)."""
    kind = system_types(org)[code]
    values: dict[str, Any] = {"effective_from": dt.date(2026, 1, 1), **fields}
    for key in ("amount", "quantity", "rate"):
        if key in values and values[key] is not None:
            values[key] = Decimal(str(values[key]))
    with org_context(org):
        row = WorkerPayItem(organisation=org, worker=worker, item_type=kind, **values)
        row.full_clean()
        row.save()
        return row
