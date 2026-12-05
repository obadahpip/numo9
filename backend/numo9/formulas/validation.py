"""Formula validation on save (H-11-T04, ADR-0014 §4).

``validate(expression, inputs, *, key=None)`` → ``Validated`` or ``FormulaInvalid`` with every
problem as ``{field: [ValidationError(message, code)]}``:

1. **key** (when given) — dotted lower-case words (``formulas.key``);
2. **inputs schema** — a list of objects ``{"name", "label", "unit", "min", "max",
   "exclusive_min", "sample"}``: ``name`` a plain identifier not starting with ``_`` and not a
   function name, unique (``formulas.inputs.name`` / ``.duplicate``); ``min`` / ``max`` /
   ``sample`` numbers (``formulas.inputs.number``), ``min`` ≤ ``max`` (``formulas.inputs.range``);
   a ``sample`` is required for the dry run and must respect the range
   (``formulas.inputs.sample``); ``unit`` and ``label`` short texts;
3. **expression** — parsed by the safe evaluator (its ``formulas.*`` code is kept);
4. **unknown variables** — every name the expression reads must be a declared input
   (``formulas.unknown_variable``, naming them);
5. **dry run** — the expression evaluated on the samples must give a finite number
   (``formulas.dry_run`` with the evaluator's reason).

``check_inputs(schema, values)`` checks values against the declared ranges at evaluation time
(``formulas.input_range``) — used by the test console and ``services.evaluate_version``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from .evaluator import FUNCTIONS, FormulaError, evaluate, parse, to_decimal
from .models import KEY_PATTERN

IDENTIFIER = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,39}$")
MAX_INPUTS = 30
SCHEMA_KEYS = frozenset({"name", "label", "unit", "min", "max", "exclusive_min", "sample"})


class FormulaInvalid(ValidationError):
    """A formula that can't be saved: ``{field: [ValidationError]}`` with ``formulas.…`` codes."""


@dataclass(frozen=True)
class Validated:
    inputs: list[dict[str, Any]]
    variables: frozenset[str]
    unused: tuple[str, ...]
    sample_result: Decimal


def _number(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    return to_decimal("value", value)


def _clean_schema(inputs: Any, errors: dict[str, list[ValidationError]]) -> list[dict[str, Any]]:
    def refuse(message: str, code: str) -> None:
        errors.setdefault("inputs", []).append(ValidationError(message, code=code))

    if not isinstance(inputs, list):
        refuse(_("Inputs must be a list of named inputs."), "formulas.inputs.list")
        return []
    if len(inputs) > MAX_INPUTS:
        refuse(
            _("A formula can have at most %(max)s inputs.") % {"max": MAX_INPUTS},
            "formulas.inputs.too_many",
        )
        return []
    cleaned: list[dict[str, Any]] = []
    seen: set[str] = set()
    for position, row in enumerate(inputs, start=1):
        if not isinstance(row, dict) or set(row) - SCHEMA_KEYS:
            refuse(
                _("Input %(n)s must be an object with name, label, unit, min, max and sample.")
                % {"n": position},
                "formulas.inputs.shape",
            )
            continue
        name = str(row.get("name") or "")
        if not IDENTIFIER.match(name) or name in FUNCTIONS:
            refuse(
                _(
                    "Input %(n)s: “%(name)s” isn't a valid name — use letters, digits and _ "
                    "(starting with a letter), not a function name."
                )
                % {"n": position, "name": name},
                "formulas.inputs.name",
            )
            continue
        if name in seen:
            refuse(
                _("The input name %(name)s is used twice.") % {"name": name},
                "formulas.inputs.duplicate",
            )
            continue
        seen.add(name)
        try:
            low, high, sample = (_number(row.get(k)) for k in ("min", "max", "sample"))
        except FormulaError:
            refuse(
                _("Input %(name)s: min, max and sample must be numbers.") % {"name": name},
                "formulas.inputs.number",
            )
            continue
        exclusive = bool(row.get("exclusive_min", False))
        if low is not None and high is not None and low > high:
            refuse(
                _("Input %(name)s: the minimum is above the maximum.") % {"name": name},
                "formulas.inputs.range",
            )
            continue
        clean = {
            "name": name,
            "label": str(row.get("label") or name)[:120],
            "unit": str(row.get("unit") or "")[:40],
            "min": None if low is None else str(low),
            "max": None if high is None else str(high),
            "exclusive_min": exclusive,
            "sample": None if sample is None else str(sample),
        }
        if sample is None:
            refuse(
                _("Input %(name)s needs a sample value for the test run.") % {"name": name},
                "formulas.inputs.sample",
            )
        elif problem := range_problem(clean, sample):
            refuse(
                _("Input %(name)s: the sample %(problem)s.") % {"name": name, "problem": problem},
                "formulas.inputs.sample",
            )
        cleaned.append(clean)
    return cleaned


def range_problem(row: Mapping[str, Any], value: Decimal) -> str | None:
    """Why ``value`` is outside the input's declared range (None when inside)."""
    low = _number(row.get("min"))
    high = _number(row.get("max"))
    if low is not None:
        if row.get("exclusive_min") and value <= low:
            return _("must be above %(min)s") % {"min": low}
        if value < low:
            return _("must be at least %(min)s") % {"min": low}
    if high is not None and value > high:
        return _("must be at most %(max)s") % {"max": high}
    return None


def check_inputs(schema: Sequence[Mapping[str, Any]], values: Mapping[str, Any]) -> None:
    """Every given value inside its declared range, else ``FormulaError(formulas.input_range)``."""
    for row in schema:
        name = str(row.get("name"))
        if name in values and values[name] is not None:
            value = to_decimal(name, values[name])
            if problem := range_problem(row, value):
                raise FormulaError(
                    "formulas.input_range", "%(name)s %(problem)s.", name=name, problem=problem
                )


def validate(expression: str, inputs: Any, *, key: str | None = None) -> Validated:
    """See the module docstring."""
    errors: dict[str, list[ValidationError]] = {}
    if key is not None and not KEY_PATTERN.match(key or ""):
        errors["key"] = [
            ValidationError(_("Use dotted lower-case words, e.g. inventory.eoq."), "formulas.key")
        ]
    schema = _clean_schema(inputs, errors)
    declared = {row["name"] for row in schema}
    names: frozenset[str] = frozenset()
    try:
        parsed = parse(expression)
        names = parsed.names
    except FormulaError as error:
        errors["expression"] = [ValidationError(error.message, code=error.code)]
        parsed = None
    if parsed is not None and "inputs" not in errors and (unknown := sorted(names - declared)):
        errors["expression"] = [
            ValidationError(
                _("Unknown variable(s) %(names)s: declare them as inputs or fix the formula.")
                % {"names": ", ".join(unknown)},
                code="formulas.unknown_variable",
            )
        ]
    result = Decimal(0)
    if parsed is not None and not errors:
        samples = {row["name"]: row["sample"] for row in schema}
        try:
            result = evaluate(parsed, samples)
        except FormulaError as error:
            errors["expression"] = [
                ValidationError(
                    _("The test run on the sample inputs failed: %(reason)s")
                    % {"reason": error.message},
                    code="formulas.dry_run",
                )
            ]
    if errors:
        raise FormulaInvalid(errors)
    unused = tuple(row["name"] for row in schema if row["name"] not in names)
    return Validated(schema, names, unused, result)
