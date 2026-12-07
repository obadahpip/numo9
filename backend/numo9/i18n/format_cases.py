"""Run the shared format fixture (``packages/i18n-format/i18n_format_cases.json``) with
``numo9.i18n.fmt`` (X-01-T07) — the Python half of the cross-check; Vitest runs the same cases
with ``@numo9/i18n-format``."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

from . import fmt

CASES_FILE = (
    Path(__file__).resolve().parents[3] / "packages" / "i18n-format" / ("i18n_format_cases.json")
)


def load_cases(path: Path = CASES_FILE) -> list[dict[str, Any]]:
    return list(json.loads(path.read_text(encoding="utf-8"))["cases"])


def run_case(case: dict[str, Any]) -> str:
    options = dict(case.get("options") or {})
    value, locale = case["value"], case["locale"]
    match case["fn"]:
        case "money":
            return fmt.money(
                value,
                locale,
                options.get("currency", "CAD"),
                accounting=bool(options.get("accounting", False)),
            )
        case "decimal":
            return fmt.decimal(value, locale, int(options.get("maxFractionDigits", 4)))
        case "percent":
            return fmt.percent(value, locale, int(options.get("maxFractionDigits", 2)))
        case "date":
            return fmt.date(dt.date.fromisoformat(value), locale, options.get("style", "short"))
        case "time":
            return fmt.time(dt.time.fromisoformat(value), locale, options.get("timeFormat", ""))
        case "dateTime":
            return fmt.datetime(
                dt.datetime.fromisoformat(value),
                locale,
                options.get("timeZone", "America/Toronto"),
                style=options.get("style", "long"),
                time_format=options.get("timeFormat", ""),
            )
    raise ValueError(f"unknown fn {case['fn']!r}")
