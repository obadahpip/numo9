"""Seed of the remittance rules (N-07-T03): ``data/remittance_rules.json``.

The CRA remitting periods and due dates of the four remitter types (T4001, chapter 8), effective
from 2020-01-01, ``client_confirmed = False`` until the client confirms them (phase plan §1.5).

``seed_rules`` is idempotent: a rule that exists (remitter type, segment, effective date) is left
alone — platform edits are never overwritten; it is run by the data migration ``remittances 0003``.
"""

from __future__ import annotations

import datetime as dt
import json
from functools import cache
from pathlib import Path
from typing import Any

SEED_FILE = Path(__file__).parent / "data" / "remittance_rules.json"
FIELDS = ("months", "start_day", "end_day", "due_kind", "due_months_after", "due_day")


@cache
def load_seed() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    return data


def seed_rules(rule_model: Any = None) -> int:
    """Create the missing seed rules; returns how many were added."""
    if rule_model is None:
        from .models import RemittanceRule

        rule_model = RemittanceRule
    seed = load_seed()
    effective_from = dt.date.fromisoformat(seed["effective_from"])
    added = 0
    for row in seed["rules"]:
        key = {
            "remitter_type": row["remitter_type"],
            "sequence": row["sequence"],
            "effective_from": effective_from,
        }
        if rule_model.objects.filter(**key).exists():
            continue
        rule_model.objects.create(
            **key,
            **{name: row.get(name) for name in FIELDS},
            due_working_days=row.get("due_working_days"),
            source=seed["source"][:300],
            note=seed["note"][:500],
            client_confirmed=False,
        )
        added += 1
    return added
