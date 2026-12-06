"""Seed of the classification factor sets (N-11-T02): ``data/classification_factor_sets.json``.

Version 1 is the CRA set of the phase plan — six factors, 19 Yes / No / Not sure questions with
weighted indicators — published from the start and ``client_confirmed = False`` until the client
confirms it (phase plan §1.5). ``seed_factor_sets`` is idempotent: a set already present (same
code and version) is left alone, so a published set is never rewritten. It is run by the data
migration ``people 0011`` with the historical models and can be re-run from a shell.
"""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any

from django.utils import timezone

SEED_FILE = Path(__file__).parent / "data" / "classification_factor_sets.json"
QUESTION_FIELDS = (
    "code",
    "position",
    "text",
    "help",
    "weight",
    "yes_indicates",
    "yes_weight",
    "yes_rationale",
    "no_indicates",
    "no_weight",
    "no_rationale",
)


@cache
def load_seed() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    return data


def seed_factor_sets(
    factor_set_model: Any = None, factor_model: Any = None, question_model: Any = None
) -> int:
    """Create the missing seeded sets (published, with their factors and questions); returns how
    many sets were added."""
    if factor_set_model is None:
        from .classification_models import ClassificationFactorSet, Factor, FactorQuestion

        factor_set_model, factor_model, question_model = (
            ClassificationFactorSet,
            Factor,
            FactorQuestion,
        )
    added = 0
    for spec in load_seed()["sets"]:
        if factor_set_model.objects.filter(code=spec["code"], version=spec["version"]).exists():
            continue
        # Built as a draft, published once complete (the live models refuse edits after that).
        row = factor_set_model.objects.create(
            code=spec["code"],
            version=spec["version"],
            name=spec["name"],
            status="draft",
            effective_from=dt.date.fromisoformat(spec["effective_from"]),
            lean_threshold=Decimal(spec["lean_threshold"]),
            quebec_note=spec.get("quebec_note", ""),
            source=spec["source"],
            note=spec.get("note", ""),
            client_confirmed=bool(spec.get("client_confirmed", False)),
        )
        for factor in spec["factors"]:
            factor_row = factor_model.objects.create(
                factor_set=row,
                code=factor["code"],
                position=factor["position"],
                title=factor["title"],
                guidance=factor["guidance"],
                quebec_note=factor.get("quebec_note", ""),
            )
            for question in factor["questions"]:
                question_model.objects.create(
                    factor=factor_row, **{name: question[name] for name in QUESTION_FIELDS}
                )
        factor_set_model.objects.filter(pk=row.pk).update(
            status="published", published_at=timezone.now()
        )
        added += 1
    return added
