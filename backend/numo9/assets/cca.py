"""The Schedule II starter set of CCA classes (I-01-T03).

``data/cca_classes_ca.json`` holds the classes a small Canadian business uses — 1, 6, 8, 10,
10.1, 12, 13, 14.1, 17, 43, 46, 50, 53, 54 and 55 — as data, with every version a class has had
(Class 10.1 and Class 54 cost limits by year, Class 50 at 45 % then 55 %, Class 53 ending on
31 December 2025). The file names its sources and notes; ``load_cca_seed()`` reads it.

``seed_cca_classes(apps)`` inserts the versions that are missing — matched on (class number,
first day) — and never changes a row that is already there, so it is idempotent: a re-run adds
0 rows. It runs from ``manage.py seed_cca_classes`` and after every ``migrate`` / test flush
(``post_migrate``, as the GIFI list and the tax adjustment categories do), so every database has
the classes before an organisation's chart is loaded (default asset types name a class, I-01-T05).
A new announcement (next year's Class 10.1 limit) is a new row in the file: end the open version
the day before (``effective_to``) and add the new one.
"""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any

from .models import cca_sort_key

SEED_PATH = Path(__file__).parent / "data" / "cca_classes_ca.json"


@cache
def load_cca_seed() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    return data


def _day(value: str | None) -> dt.date | None:
    return dt.date.fromisoformat(value) if value else None


def _amount(value: str | None) -> Decimal | None:
    return Decimal(value) if value not in (None, "") else None


def seed_cca_classes(apps: Any = None) -> int:
    """Insert the starter-set versions that are missing; returns how many rows were added.

    ``apps`` — an app registry (the historical one in ``post_migrate`` or a data migration);
    default: the installed apps."""
    if apps is None:
        from django.apps import apps as global_apps

        apps = global_apps
    model = apps.get_model("assets", "CCAClass")
    existing = set(model.objects.values_list("class_no", "effective_from"))
    rows = []
    for row in load_cca_seed()["classes"]:
        start = _day(row["effective_from"])
        if (row["class_no"], start) in existing:
            continue
        rows.append(
            model(
                class_no=row["class_no"],
                description=row["description"],
                rate=_amount(row["rate"]),
                method=row["method"],
                half_year_rule=row["half_year_rule"],
                aii_eligible=row["aii_eligible"],
                immediate_expensing_eligible=row["immediate_expensing_eligible"],
                cost_cap=_amount(row["cost_cap"]),
                effective_from=start,
                effective_to=_day(row["effective_to"]),
                sort_key=cca_sort_key(row["class_no"]),
            )
        )
    model.objects.bulk_create(rows)
    return len(rows)
