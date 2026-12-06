"""Seed of the ROE reference tables (N-09-T02) from ``data/roe_reference.json`` (N-09-T01).

Reason codes (block 16), pay-period lookback rules (block 6 → 15A / 15B / 15C counts) and the
block 17A / 17C / 19 codes, as documented in docs/payroll/roe.md. ``seed_reference`` is idempotent:
it creates missing rows and updates names, flags and notes of existing ones (codes are never
deleted — a code Service Canada retires is marked inactive by a later data change). It runs from
the data migration ``roe 0002`` and can be re-run from a shell.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

SEED_FILE = Path(__file__).parent / "data" / "roe_reference.json"


@cache
def load_reference() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    return data


def seed_reference(
    reason_model: Any = None, rule_model: Any = None, money_model: Any = None
) -> int:
    """Create or update the reference rows; returns how many were created."""
    if reason_model is None or rule_model is None or money_model is None:
        from .models import ROEMoneyCode, ROEPayPeriodRule, ROEReasonCode

        reason_model, rule_model, money_model = ROEReasonCode, ROEPayPeriodRule, ROEMoneyCode
    data = load_reference()
    created = 0
    for sort, row in enumerate(data["reason_codes"], start=1):
        _, made = reason_model.objects.update_or_create(
            code=row["code"],
            defaults={
                "group": row["group"],
                "name_en": row["name_en"],
                "name_fr": row["name_fr"],
                "recall_allowed": row["recall_allowed"],
                "needs_comment": row["needs_comment"],
                "note": row["note"],
                "sort": sort,
            },
        )
        created += made
    for sort, row in enumerate(data["pay_period_rules"], start=1):
        _, made = rule_model.objects.update_or_create(
            code=row["code"],
            defaults={
                "name_en": row["name_en"],
                "name_fr": row["name_fr"],
                "periods_per_year": row["periods_per_year"],
                "hours_periods": row["hours_periods"],
                "earnings_periods": row["earnings_periods"],
                "total_earnings_periods": row["total_earnings_periods"],
                "sort": sort,
            },
        )
        created += made
    for sort, row in enumerate(data["money_codes"], start=1):
        _, made = money_model.objects.update_or_create(
            block=row["block"],
            code=row["code"],
            defaults={
                "name_en": row["name_en"],
                "name_fr": row["name_fr"],
                "note": row["note"],
                "sort": sort,
            },
        )
        created += made
    return created
