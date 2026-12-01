"""Durations as people type them (J-02-T08): ``"1:30"``, ``"1.5"``, ``"1,5"``, ``"1h30"``,
``"1 h 30"``, ``"90m"``, ``"90 min"``, ``"2"`` (hours) — all to whole minutes.

The week grid parses in the browser (``frontend/src/timesheets/duration.ts``, the same rules);
the API accepts ``duration`` text as well as ``minutes`` so imports and other clients get the same
reading. Decimal hours round to the nearest minute (``0.33`` → 20). ``None`` when the text isn't a
duration; a negative duration is never one.
"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

_CLOCK = re.compile(r"^(\d{1,3}):([0-5]?\d)$")
_HOURS_MINUTES = re.compile(r"^(?:(\d+(?:[.,]\d+)?)\s*h(?:rs?|ours?)?)?\s*(?:(\d+)\s*m(?:in)?s?)?$")
_PLAIN = re.compile(r"^\d+(?:[.,]\d+)?$|^[.,]\d+$")


def parse_duration(text: str | None) -> int | None:
    value = (text or "").strip().lower()
    if not value:
        return None
    if match := _CLOCK.match(value):
        return int(match.group(1)) * 60 + int(match.group(2))
    if _PLAIN.match(value):
        return _hours(value)
    # "1h30": minutes after an "h" without a unit.
    if match := re.match(r"^(\d+)\s*h\s*(\d{1,2})$", value):
        return int(match.group(1)) * 60 + int(match.group(2))
    match = _HOURS_MINUTES.match(value)
    if match and (match.group(1) or match.group(2)):
        total = _hours(match.group(1)) if match.group(1) else 0
        if total is None:
            return None
        return total + (int(match.group(2)) if match.group(2) else 0)
    return None


def _hours(text: str) -> int | None:
    try:
        hours = Decimal(text.replace(",", "."))
    except InvalidOperation:
        return None
    return int((hours * 60).quantize(Decimal("1"), ROUND_HALF_UP))
