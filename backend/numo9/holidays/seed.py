"""Seed of the statutory holiday calendars (N-13-T02): ``data/stat_holidays.json``.

2026 and 2027 calendars of the 13 provinces and territories and federal, generated from the
statutory rules (fixed dates, nth Monday, Monday before May 25, Easter − 2 days) and cross-checked
with the ``holidays`` library 0.110 (Canada, public category) — the library is not a runtime
dependency. Each calendar carries its statute as source and a confidence note, and stays
``client_confirmed = False`` until the client confirms it (phase plan §1.5).

``seed_calendars`` is idempotent: an existing calendar (jurisdiction, year) and its holidays are
left alone — platform edits are never overwritten; it is run by the data migration
``holidays 0002`` and can be re-run from a shell when a year is added to the file.

``seed_stat_pay_rules`` (N-13-T03) loads ``data/stat_pay_rules.json`` the same way (data
migration ``holidays 0004``): the statutory holiday pay rules of ON, BC, AB, QC, NS, MB, SK and
federal in force in 2026, each with its statute and a note, unconfirmed.
"""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any

SEED_FILE = Path(__file__).parent / "data" / "stat_holidays.json"


@cache
def load_seed() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    return data


def seed_calendars(calendar_model: Any = None, holiday_model: Any = None) -> int:
    """Create the missing seed calendars with their holidays; returns how many were added."""
    if calendar_model is None or holiday_model is None:
        from .models import StatHoliday, StatHolidayCalendar

        calendar_model, holiday_model = StatHolidayCalendar, StatHoliday
    added = 0
    for row in load_seed()["calendars"]:
        key = {"jurisdiction": row["jurisdiction"], "year": int(row["year"])}
        if calendar_model.objects.filter(**key).exists():
            continue
        calendar = calendar_model.objects.create(
            **key, source=row["source"][:300], note=row["note"][:500], client_confirmed=False
        )
        holiday_model.objects.bulk_create(
            holiday_model(
                calendar=calendar,
                code=h["code"],
                name=h["name"],
                name_fr=h["name_fr"],
                date=dt.date.fromisoformat(h["date"]),
                observed_on=dt.date.fromisoformat(h["observed_on"]),
            )
            for h in row["holidays"]
        )
        added += 1
    return added


# ---- statutory holiday pay rules (N-13-T03) ----------------------------------------------------

RULES_FILE = Path(__file__).parent / "data" / "stat_pay_rules.json"
#: Every field a seed rule row carries besides jurisdiction / variant (the model's parameters).
RULE_FIELDS = (
    "min_days_employed",
    "qualifying_days",
    "qualifying_window_days",
    "qualifying_counts_paid_days_off",
    "requires_adjacent_days",
    "regular_day_weeks",
    "regular_day_window_weeks",
    "forfeit_on_no_show",
    "lookback_basis",
    "lookback_length",
    "included_earnings",
    "divisor_method",
    "divisor",
    "divisor_counts_paid_days_off",
    "premium_multiplier",
    "premium_hours_cap",
    "premium_multiplier_after_cap",
    "ineligible_multiplier",
    "substitute_day_allowed",
    "substitute_multiplier",
)
DECIMAL_FIELDS = frozenset(
    {
        "divisor",
        "premium_multiplier",
        "premium_hours_cap",
        "premium_multiplier_after_cap",
        "ineligible_multiplier",
        "substitute_multiplier",
    }
)


@cache
def load_rules() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(RULES_FILE.read_text(encoding="utf-8"))
    return data


def seed_stat_pay_rules(model: Any = None) -> int:
    """Create the missing seed stat-pay rules (same jurisdiction, variant and start = present);
    returns how many were added. Platform edits are never overwritten."""
    if model is None:
        from .models import StatPayRule

        model = StatPayRule
    data = load_rules()
    start = dt.date.fromisoformat(data["effective_from"])
    added = 0
    for row in data["rules"]:
        key = {
            "jurisdiction": row["jurisdiction"],
            "variant": row["variant"],
            "effective_from": start,
        }
        if model.objects.filter(**key).exists():
            continue
        values = {
            field: (
                Decimal(str(row[field]))
                if field in DECIMAL_FIELDS and row[field] is not None
                else row[field]
            )
            for field in RULE_FIELDS
        }
        model.objects.create(
            **key,
            **values,
            source=row["source"][:300],
            note=row["note"],
            client_confirmed=False,
        )
        added += 1
    return added
