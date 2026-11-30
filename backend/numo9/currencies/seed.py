"""Seed of the ISO 4217 currency list (R-01-T01): ``data/iso4217.json``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DATA = Path(__file__).resolve().parent / "data" / "iso4217.json"


def iso_currencies() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = json.loads(DATA.read_text(encoding="utf-8"))
    return rows


def seed_currencies(model: Any) -> int:
    """Create or update every currency of the list (idempotent); returns the number of rows."""
    for row in iso_currencies():
        model.objects.update_or_create(
            code=row["code"],
            defaults={
                "name": row["name"],
                "name_fr": row["name_fr"] if row["name_fr"] != row["code"] else "",
                "minor_units": row["minor_units"],
                "is_active": True,
            },
        )
    return len(iso_currencies())
