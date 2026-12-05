"""FN-04-T17 — client-formula placeholder for finance.cost_of_forgoing_discount.

``tests/fixtures/finance/credit_terms/client_formula_placeholder.yaml`` holds the place of the
client's own cost-of-forgoing formula and the figures they verified: **not yet received**. The
acceptance test is ``xfail(strict=True)``: it is reported as xfail and can never pass until the
client's material is filled in, their version is loaded in the Formula Registry and the marker is
removed (the YAML says how). Meanwhile the fixture is checked to be well formed and the Numo9
default to be the version in use, with its label and figures.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from numo9.finance.formula_defaults import COST_OF_FORGOING_KEY
from numo9.formulas import services
from numo9.formulas.models import DEFAULT_SOURCE_NOTE

pytestmark = pytest.mark.django_db
FIXTURE = (
    Path(__file__).parent
    / "fixtures"
    / "finance"
    / "credit_terms"
    / "client_formula_placeholder.yaml"
)
PENDING = "Client finance material (their cost-of-forgoing formula and figures) not yet received"


def _data() -> dict[str, Any]:
    loaded: dict[str, Any] = yaml.safe_load(FIXTURE.read_text())
    return loaded


def _pct(value: Decimal) -> str:
    return f"{(value * 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)}"


def test_placeholder_is_well_formed_and_the_default_is_in_use() -> None:
    data = _data()
    assert data["key"] == COST_OF_FORGOING_KEY
    assert data["status"] == "not yet received"
    assert data["client"] == {"expression": None, "inputs": None, "source": None}
    formula = services.require(COST_OF_FORGOING_KEY)
    assert formula.is_default and formula.source_note == DEFAULT_SOURCE_NOTE
    assert formula.expression == data["numo9_default"]["expression"]
    assert data["numo9_default"]["label"] == DEFAULT_SOURCE_NOTE
    for case in data["cases"]:
        value = services.evaluate_version(formula, {"d": case["d"], "N": case["N"], "D": case["D"]})
        assert _pct(value.value) == case["numo9_default_pct"], case["terms"]
        assert case["client_pct"] is None


@pytest.mark.xfail(strict=True, reason=PENDING)
def test_client_formula_matches_the_client_figures() -> None:
    data = _data()
    assert data["status"] == "received", PENDING
    client = data["client"]
    assert client["expression"], PENDING
    formula = services.require(COST_OF_FORGOING_KEY)
    assert not formula.is_default, "the client's version must be loaded in the registry"
    assert formula.expression == client["expression"]
    for case in data["cases"]:
        value = services.evaluate_version(formula, {"d": case["d"], "N": case["N"], "D": case["D"]})
        assert _pct(value.value) == case["client_pct"], case["terms"]
