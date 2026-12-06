"""Seed of the statutory holiday calendars (N-13-T02): ``data/stat_holidays.json``.

2026 and 2027 calendars of the 13 provinces and territories and federal, generated from the
statutory rules (fixed dates, nth Monday, Monday before May 25, Easter − 2 days) and cross-checked
with the ``holidays`` library 0.110 (Canada, public category) — the library is not a runtime
dependency. Each calendar carries its statute as source and a confidence note, and stays
``client_confirmed = False`` until the client confirms it (phase plan §1.5).

``seed_calendars`` is idempotent: an existing calendar (jurisdiction, year) and its holidays are
left alone — platform edits are never overwritten; it is run by the data migration
``holidays 0002`` and can be re-run from a shell when a year is added to the file.
"""

from __future__ import annotations

import datetime as dt
import json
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
