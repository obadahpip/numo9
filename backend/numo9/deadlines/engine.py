"""The upsert engine (O-04-T08): an organisation's derived deadlines made equal to what its
sources imply, by natural key.

``regenerate(organisation, now=None, only=None)`` — in one transaction, holding a per-organisation
advisory lock (two workers regenerating the same organisation run one after the other):

1. every generator's ``Planned`` rows (``generators.plan_all``; ``only`` limits the generators —
   the rows of the other generators are then left alone);
2. each row is **upserted by its natural key**: created when new, updated when a field or its
   status differs, untouched otherwise — so a regeneration that finds nothing new writes
   nothing (``changes == 0``);
3. a derived deadline whose key the sources no longer imply is **removed only while it is not
   done**: a filed or paid deadline stays as history (G-03a never moves a filed period either).
   Custom entries are never touched.

The status comes from ``status.resolve_planned`` (O-04-T11: the sources' filed / paid, else
overdue / due soon / upcoming against ``now``); a deadline already marked done stays done (a G-09
"paid" mark, a filing recorded between two regenerations); ``filed_at`` / ``paid_at`` record when
it was first seen done.

Returns ``{"created", "updated", "deleted", "unchanged", "kept", "changes"}``.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from django.db import connection, transaction
from django.utils import timezone

from numo9.tenancy.context import org_context

from .generators import GENERATORS, Context, Planned, plan_all
from .models import DONE_STATUSES, Deadline, DeadlineStatus

#: The fields a regeneration writes (and compares).
FIELDS = (
    "type",
    "label",
    "registration_id",
    "registration_ref",
    "period_start",
    "period_end",
    "nominal_due_date",
    "due_date",
    "due_at",
    "amount",
    "source_type",
    "source_ref",
    "details",
    "status",
)

#: Generator → the deadline types it owns (``only=`` regenerations leave the others alone).
OWNED_TYPES: dict[str, frozenset[str]] = {
    "sales_tax": frozenset({"gst_hst_return", "gst_hst_payment", "qst_return", "qst_payment"}),
    "payroll": frozenset({"payroll_remittance"}),
    "corporate": frozenset({"t2", "corp_balance_due", "corp_instalment"}),
    "year_end": frozenset({"t4", "t4a", "t5", "rl1"}),
    "engagements": frozenset({"engagement"}),
}


def lock(organisation: Any) -> None:
    """Per-organisation advisory lock, released at the end of the transaction."""
    if connection.vendor != "postgresql":  # pragma: no cover - PostgreSQL only
        return
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s))", [f"deadlines:{organisation.pk}"]
        )


def _values(item: Planned, status: str) -> dict[str, Any]:
    return {
        "type": item.type,
        "label": item.label[:200],
        "registration_id": item.registration.pk if item.registration is not None else None,
        "registration_ref": (item.registration_ref or "-")[:40],
        "period_start": item.period_start,
        "period_end": item.period_end,
        "nominal_due_date": item.nominal_due_date,
        "due_date": item.due_date,
        "due_at": item.due_at,
        "amount": item.amount.quantize(Decimal("0.01")) if item.amount is not None else None,
        "source_type": item.source_type,
        "source_ref": item.source_ref[:60],
        "details": item.details,
        "status": status,
    }


def _same(row: Deadline, values: dict[str, Any]) -> bool:
    for name, value in values.items():
        current = getattr(row, name)
        if isinstance(current, dt.datetime) and isinstance(value, dt.datetime):
            if current != value:
                return False
        elif isinstance(current, Decimal) or isinstance(value, Decimal):
            if (current is None) != (value is None) or (
                current is not None and Decimal(current) != Decimal(value)
            ):
                return False
        elif current != value:
            return False
    return True


def _apply(row: Deadline, values: dict[str, Any], moment: dt.datetime) -> None:
    for name, value in values.items():
        setattr(row, name, value)
    # when it became filed / paid (first seen); cleared if the source no longer says so
    row.filed_at = (row.filed_at or moment) if row.status == DeadlineStatus.FILED else None
    row.paid_at = (row.paid_at or moment) if row.status == DeadlineStatus.PAID else None


def _owned(only: Iterable[str] | None) -> frozenset[str] | None:
    if only is None:
        return None
    types: set[str] = set()
    for name in only:
        types |= OWNED_TYPES.get(name, frozenset())
    return frozenset(types)


def regenerate(
    organisation: Any,
    *,
    now: dt.datetime | None = None,
    today: dt.date | None = None,
    only: list[str] | None = None,
) -> dict[str, int]:
    """Make the organisation's derived deadlines equal to its sources (module docstring)."""
    from .status import enrich, resolve_planned

    moment = now or timezone.now()
    counts = dict.fromkeys(("created", "updated", "deleted", "unchanged", "kept"), 0)
    names = [n for n in GENERATORS if only is None or n in only]
    with org_context(organisation), transaction.atomic():
        lock(organisation)
        ctx = Context.of(organisation, today)
        planned: dict[str, Planned] = {}
        for item in plan_all(ctx, names):
            planned[item.natural_key] = item
        owned = _owned(only)
        existing_rows = Deadline.objects.filter(derived=True, deleted_at__isnull=True)
        if owned is not None:
            existing_rows = existing_rows.filter(type__in=list(owned))
        existing = {row.natural_key: row for row in existing_rows}
        for key, item in planned.items():
            row = existing.pop(key, None)
            sticky = row.status if row is not None and row.status in DONE_STATUSES else ""
            enrich(ctx, item)
            values = _values(item, resolve_planned(ctx, item, moment, sticky))
            if row is None:
                row = Deadline(
                    organisation=organisation, natural_key=key, derived=True, generated_at=moment
                )
                _apply(row, values, moment)
                row.save()
                counts["created"] += 1
            elif _same(row, values):
                counts["unchanged"] += 1
            else:
                _apply(row, values, moment)
                row.generated_at = moment
                row.save()
                counts["updated"] += 1
        for row in existing.values():
            if row.status in DONE_STATUSES:
                counts["kept"] += 1  # history: a filed or paid deadline is never removed
            else:
                row.delete()
                counts["deleted"] += 1
    counts["changes"] = counts["created"] + counts["updated"] + counts["deleted"]
    return counts
