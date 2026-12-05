"""Loading the client's KPI formulas as approved versions (H-13-T11; procedure:
``docs/analytics/client-kpis.md`` § Loading procedure).

The client's management-accounting material (Agreement 9.1(b)) is transcribed into
``backend/tests/fixtures/analytics/client_kpis.yaml`` (H-13-T12):

.. code-block:: yaml

    material:
      status: received            # not_yet_received until the material arrives
      received_on: 2027-01-15
      reference: "Client management-accounting manual v3"
    formulas:                     # one entry per KPI whose formula the client gives
      - kpi: kpi.inventory.gross_margin_pct
        expression: "(R - C) / R * 100"
        source: "Manual v3, p. 12, §4.1"
        effective_from: 2000-01-01   # optional (default: 2000-01-01, every period)
        inputs:                      # optional: default = the Numo9 default's inputs schema
          - {name: R, label: Net sales, unit: CAD, sample: "1000"}
    cases: [...]                  # worked examples — the acceptance fixtures (T12)

``read_material(path)`` parses and checks the file (``MaterialInvalid`` naming the entry):
``material.status`` is ``received`` or ``not_yet_received``; every formula names an active KPI and
an expression; every input variable of the expression is **bound** to a catalogue source by the
KPI (a client formula needing a figure outside the catalogue is refused: add the data source as a
task first — never free SQL).

``load(material, author, approver, organisation=None, practice=None)`` — refused unless the status
is ``received``; in **one transaction** each formula becomes a new draft version of its KPI's
formula key (validated by the registry: syntax, allow-list, unknown variables, dry run) with the
source note "Client formula — <source>", owned by the platform (default), a practice or one
organisation, then — when an approver is given — approved by that **other** person (the registry
refuses self-approval). Approved client versions win over the Numo9 default by resolution; the
tiles lose their "Default formula" badge. Without an approver the drafts wait for approval in the
formula admin. Every step is audited by the registry (``formulas.formula.*``).

``manage.py load_client_kpis <file> --author <email> [--approver <email>] [--organisation <id> |
--practice <id>] [--dry-run]`` runs it and prints what it did.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from django.db import transaction

STATUSES = ("not_yet_received", "received")
DEFAULT_EFFECTIVE_FROM = dt.date(2000, 1, 1)
SOURCE_PREFIX = "Client formula — "


class MaterialInvalid(ValueError):
    """The fixture file doesn't follow the schema; ``problems`` name the entries."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


class MaterialNotReceived(RuntimeError):
    """``material.status`` isn't ``received``: nothing to load yet."""


@dataclass(frozen=True)
class ClientFormula:
    kpi: str
    expression: str
    source: str
    effective_from: dt.date = DEFAULT_EFFECTIVE_FROM
    inputs: list[dict[str, Any]] | None = None


@dataclass(frozen=True)
class Material:
    status: str
    received_on: dt.date | None
    reference: str
    formulas: list[ClientFormula] = field(default_factory=list)
    cases: list[dict[str, Any]] = field(default_factory=list)

    @property
    def received(self) -> bool:
        return self.status == "received"


def _date(value: Any) -> dt.date | None:
    if value in (None, ""):
        return None
    if isinstance(value, dt.date):
        return value
    return dt.date.fromisoformat(str(value))


def parse_material(data: Any) -> Material:
    """The material of a loaded YAML document (checked; ``MaterialInvalid``)."""
    from numo9.formulas.evaluator import FormulaError, variables

    from .models import KpiDefinition

    problems: list[str] = []
    if not isinstance(data, dict):
        raise MaterialInvalid(["the file must be a mapping with material / formulas / cases"])
    head = data.get("material") or {}
    status = head.get("status")
    if status not in STATUSES:
        problems.append(f"material.status must be one of {', '.join(STATUSES)}")
    try:
        received_on = _date(head.get("received_on"))
    except ValueError:
        problems.append("material.received_on must be a date (YYYY-MM-DD)")
        received_on = None
    formulas: list[ClientFormula] = []
    definitions = {d.key: d for d in KpiDefinition.objects.filter(active=True)}
    for index, entry in enumerate(data.get("formulas") or []):
        where = f"formulas[{index}]"
        entry = entry if isinstance(entry, dict) else {}
        definition = definitions.get(str(entry.get("kpi")))
        expression = str(entry.get("expression") or "").strip()
        if definition is None:
            problems.append(f"{where}.kpi: no active KPI {entry.get('kpi')!r}")
            continue
        if not expression:
            problems.append(f"{where}.expression is required")
            continue
        if not str(entry.get("source") or "").strip():
            problems.append(f"{where}.source: name the document and page")
        try:
            names = variables(expression)
        except FormulaError as error:
            problems.append(f"{where}.expression: {error.message}")
            continue
        unbound = sorted(set(names) - set(definition.bindings or {}))
        if unbound:
            problems.append(
                f"{where}: inputs {', '.join(unbound)} have no data source — add the source to "
                "the catalogue (a task) and bind it to the KPI first"
            )
        try:
            effective = _date(entry.get("effective_from")) or DEFAULT_EFFECTIVE_FROM
        except ValueError:
            problems.append(f"{where}.effective_from must be a date (YYYY-MM-DD)")
            continue
        inputs = entry.get("inputs")
        formulas.append(
            ClientFormula(
                kpi=definition.key,
                expression=expression,
                source=str(entry.get("source") or "").strip(),
                effective_from=effective,
                inputs=list(inputs) if isinstance(inputs, list) else None,
            )
        )
    cases = [c for c in (data.get("cases") or []) if isinstance(c, dict)]
    if problems:
        raise MaterialInvalid(problems)
    return Material(
        status=str(status),
        received_on=received_on,
        reference=str(head.get("reference") or ""),
        formulas=formulas,
        cases=cases,
    )


def read_material(path: str | Path) -> Material:
    import yaml

    with open(path, encoding="utf-8") as handle:
        return parse_material(yaml.safe_load(handle))


def _inputs_for(client: ClientFormula, definition: Any) -> list[dict[str, Any]]:
    """The client's inputs schema, or the Numo9 default's rows for the variables used."""
    from numo9.formulas.evaluator import variables
    from numo9.formulas.services import resolve

    if client.inputs is not None:
        return client.inputs
    default = resolve(definition.formula_key)
    rows = {str(r.get("name")): dict(r) for r in (default.inputs if default else []) or []}
    out = []
    for name in sorted(variables(client.expression)):
        row = rows.get(name) or {"name": name, "label": name, "unit": "", "sample": "1"}
        out.append(row)
    return out


@dataclass
class LoadResult:
    created: list[Any] = field(default_factory=list)
    approved: list[Any] = field(default_factory=list)


def load(
    material: Material,
    author: Any,
    approver: Any = None,
    *,
    organisation: Any = None,
    practice: Any = None,
) -> LoadResult:
    """Every client formula as a new version (module docstring); all or nothing."""
    from numo9.formulas import services

    from .models import KpiDefinition

    if not material.received:
        raise MaterialNotReceived(
            "The client's KPI material is not yet received (material.status): nothing to load."
        )
    result = LoadResult()
    with transaction.atomic():
        for client in material.formulas:
            definition = KpiDefinition.objects.get(key=client.kpi)
            draft = services.create_draft(
                key=definition.formula_key,
                name=definition.name,
                description=definition.description,
                expression=client.expression,
                inputs=_inputs_for(client, definition),
                effective_from=client.effective_from,
                output_unit={"percent": "%", "ratio": "ratio"}.get(
                    definition.unit, definition.unit
                ),
                source_note=f"{SOURCE_PREFIX}{client.source}",
                organisation=organisation,
                practice=practice,
                user=author,
            )
            result.created.append(draft)
            if approver is not None:
                result.approved.append(services.approve(draft, approver))
    return result
