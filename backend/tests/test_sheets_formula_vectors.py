"""L-01-T04 / T05 — the server formula engine on the shared test vectors.

Acceptance: ≥ 300 vectors, identical on both sides — this file and
``frontend/src/sheets/engine/vectors.test.ts`` run the same
``tests/fixtures/sheets/formula_vectors.json`` (spec: docs/architecture/sheets-formula-language.md).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from numo9.sheets.formula import recalculate
from numo9.sheets.formula.values import to_json

VECTORS = json.loads(
    (Path(__file__).parent / "fixtures" / "sheets" / "formula_vectors.json").read_text("utf-8")
)


def _sheets(vector: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if "fixture" in vector:
        return copy.deepcopy(VECTORS["fixtures"][vector["fixture"]])
    return copy.deepcopy(vector.get("sheets") or {"Sheet1": {}})


def run(vector: dict[str, Any]) -> dict[str, Any]:
    """``{"Tab!A1": json value}`` of the cells the vector checks."""
    sheets = _sheets(vector)
    if "formula" in vector:
        tab, where = (vector.get("at") or VECTORS["default_at"]).split("!")
        sheets[tab][where] = {"f": vector["formula"]}
        wanted = {f"{tab}!{where}": vector["expect"]}
    else:
        wanted = vector["expect_cells"]
    values = recalculate(sheets)
    found = {}
    for key in wanted:
        tab, where = key.rsplit("!", 1)
        found[key] = to_json(values[(tab, where)])
    return found


def same(actual: Any, expected: Any) -> bool:
    if isinstance(expected, bool) or isinstance(actual, bool):
        return actual is expected
    if isinstance(expected, int | float):
        return isinstance(actual, int | float) and float(actual) == float(expected)
    return bool(actual == expected)


def test_there_are_at_least_300_vectors_with_unique_ids() -> None:
    ids = [v["id"] for v in VECTORS["vectors"]]
    assert len(ids) >= 300 and len(set(ids)) == len(ids)


@pytest.mark.parametrize("vector", VECTORS["vectors"], ids=lambda v: v["id"])
def test_vector(vector: dict[str, Any]) -> None:
    found = run(vector)
    wanted = (
        {next(iter(found)): vector["expect"]} if "formula" in vector else vector["expect_cells"]
    )
    for key, value in wanted.items():
        assert same(found[key], value), (
            f"{vector.get('formula') or key}: {found[key]!r} ≠ {value!r}"
        )
