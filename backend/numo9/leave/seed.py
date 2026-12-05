"""Seed of the provincial / federal leave rules (M-03-T02): ``data/provincial_leave_rules.json``.

Employment-standards **minimums** in force in 2026 for the 13 provinces and territories and the
federal jurisdiction (vacation for all 14; sick, bereavement, family responsibility and personal
leave where GMA is confident of the statute), each with its source and a confidence note, and
``client_confirmed = False`` until the client confirms it (phase plan §1.5). ``seed_rules`` is
idempotent: a version already present (same jurisdiction, type, threshold and start) is left
alone; it is run by the data migration ``leave 0002`` and can be re-run from a shell.
"""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any

SEED_FILE = Path(__file__).parent / "data" / "provincial_leave_rules.json"


@cache
def load_seed() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    return data


def _decimal(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def seed_rules(model: Any = None) -> int:
    """Create the missing seed rows; returns how many were added."""
    if model is None:
        from .models import ProvincialLeaveRule

        model = ProvincialLeaveRule
    data = load_seed()
    start = dt.date.fromisoformat(data["effective_from"])
    added = 0
    for row in data["rules"]:
        key = {
            "jurisdiction": row["jurisdiction"],
            "leave_type": row["leave_type"],
            "service_years": int(row["service_years"]),
            "effective_from": start,
        }
        if model.objects.filter(**key).exists():
            continue
        model.objects.create(
            **key,
            weeks=_decimal(row["weeks"]),
            vacation_pct=_decimal(row["vacation_pct"]),
            days=_decimal(row["days"]),
            paid_days=_decimal(row["paid_days"]),
            source=row["source"][:300],
            note=row["note"][:500],
            client_confirmed=False,
        )
        added += 1
    return added
