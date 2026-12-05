"""Numo9's default formulas (H-11-T05, ADR-0014 §4): how a deliverable registers one.

A default is a ``DefaultFormula`` spec: key, name, expression, inputs schema, output unit. It is
created once as **version 1 at platform scope, approved by the system**, ``is_default`` and
labelled "Numo9 default — replace with client formula", effective from 2000-01-01 (so every
calculation date resolves). An existing platform version of the key is never touched: the client's
formula is loaded as a new approved version (organisation, practice or platform) and wins by the
resolution order / effective date.

How a deliverable registers its defaults (FN-04, H-12, H-13, FN-05 — H-11's are in
``numo9.inventory.eoq_formulas``):

1. declare the specs in a module of its app::

       from numo9.formulas.seeding import DefaultFormula, declare

       COST_OF_FORGOING = DefaultFormula(
           key="finance.cost_of_forgoing_discount",
           name="Cost of forgoing a cash discount",
           expression="(d/(1-d))*(365/(N-Dd))",
           inputs=[{"name": "d", "label": "Discount", "unit": "ratio", "min": "0",
                    "max": "1", "sample": "0.02"}, ...],
           output_unit="ratio/year",
       )
       declare(COST_OF_FORGOING)   # re-seeded after every migrate / test flush

2. add a data migration depending on ``("formulas", "0001_formulas")``::

       from numo9.formulas.seeding import seed_operation
       from numo9.finance.formula_defaults import COST_OF_FORGOING

       class Migration(migrations.Migration):
           dependencies = [("formulas", "0001_formulas"), ...]
           operations = [seed_operation(COST_OF_FORGOING)]

The spec is validated like any formula (schema, unknown variables, dry run on its samples) —
an invalid default fails the migration. ``seed`` is idempotent; ``FormulasConfig.ready`` re-runs it
for every declared spec after each migrate and flush (test databases are flushed between
transactional tests), like the catalogue's feature keys.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from django.db import migrations
from django.utils import timezone

from .models import DEFAULT_SOURCE_NOTE
from .validation import validate

DEFAULT_EFFECTIVE_FROM = dt.date(2000, 1, 1)


@dataclass(frozen=True)
class DefaultFormula:
    key: str
    name: str
    expression: str
    inputs: list[dict[str, Any]] = field(default_factory=list)
    output_unit: str = ""
    description: str = ""
    source_note: str = DEFAULT_SOURCE_NOTE
    effective_from: dt.date = DEFAULT_EFFECTIVE_FROM


#: Every declared default, by key (``declare``).
DEFAULTS: dict[str, DefaultFormula] = {}


def declare(*specs: DefaultFormula) -> None:
    """Register defaults to be re-seeded after every migrate / flush (idempotent)."""
    for spec in specs:
        DEFAULTS[spec.key] = spec


def seed(apps: Any, specs: Iterable[DefaultFormula]) -> list[str]:
    """Create the platform v1 of every spec whose key has no platform version yet; the keys
    created. Works with migration (historical) models: no audit, no custom ``save``."""
    Formula = apps.get_model("formulas", "Formula")
    created: list[str] = []
    for spec in specs:
        checked = validate(spec.expression, spec.inputs, key=spec.key)
        exists = Formula.objects.filter(
            key=spec.key, scope="platform", organisation__isnull=True, practice__isnull=True
        ).exists()
        if exists:
            continue
        Formula.objects.create(
            key=spec.key,
            scope="platform",
            version=1,
            name=spec.name,
            description=spec.description,
            expression=spec.expression,
            inputs=checked.inputs,
            output_unit=spec.output_unit,
            status="approved",
            effective_from=spec.effective_from,
            source_note=spec.source_note,
            is_default=True,
            approved_at=timezone.now(),
        )
        created.append(spec.key)
    return created


def seed_operation(*specs: DefaultFormula) -> migrations.RunPython:
    """A data-migration operation seeding ``specs`` (reverse: removes their untouched default)."""

    def forward(apps: Any, schema_editor: Any) -> None:
        seed(apps, specs)

    def backward(apps: Any, schema_editor: Any) -> None:
        Formula = apps.get_model("formulas", "Formula")
        Formula.objects.filter(
            key__in=[s.key for s in specs], scope="platform", version=1, is_default=True
        ).delete()

    return migrations.RunPython(forward, backward)


def seed_declared(apps: Any) -> list[str]:
    """``seed`` for every declared default (post-migrate hook)."""
    return seed(apps, list(DEFAULTS.values()))
