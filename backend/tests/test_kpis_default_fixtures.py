"""H-13-T12 — Numo9 default KPI fixtures (tests/fixtures/analytics/default_kpis.yaml): every
default formula on known inputs equals the hand-worked value (rounded half-up to the KPI's
decimals), the n/a cases say why, and the October books give the fixture KPIs end to end."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from numo9.formulas.evaluator import FormulaError
from numo9.formulas.services import evaluate_version, resolve
from numo9.kpis.evaluation import evaluate_period, rounded
from numo9.kpis.models import KpiDefinition
from tests.kpi_helpers import kpi_books, map_cost

pytestmark = pytest.mark.django_db
FIXTURE = yaml.safe_load(
    (Path(__file__).parent / "fixtures" / "analytics" / "default_kpis.yaml").read_text("utf-8")
)
CASES = FIXTURE["formula_cases"]


def test_every_default_kpi_has_a_fixture() -> None:
    covered = {case["kpi"] for case in CASES}
    keys = {k.rsplit(".", 1)[1] for k in KpiDefinition.objects.filter(group="inventory")
            .values_list("key", flat=True)}  # fmt: skip
    assert covered == keys == set(FIXTURE["books"]["expected"])


@pytest.mark.parametrize("case", CASES, ids=[f"{c['kpi']}-{i}" for i, c in enumerate(CASES)])
def test_default_formula_case(case: dict[str, Any]) -> None:
    definition = KpiDefinition.objects.get(key=f"kpi.inventory.{case['kpi']}")
    formula = resolve(definition.formula_key)
    assert formula is not None and formula.is_default
    if "na" in case:
        with pytest.raises(FormulaError) as refused:
            evaluate_version(formula, case["inputs"])
        assert refused.value.code in ("formulas.division_by_zero", "formulas.domain")
        return
    value = evaluate_version(formula, case["inputs"]).value
    assert rounded(value, definition.decimals) == Decimal(case["expected"])


def test_books_end_to_end() -> None:
    books = kpi_books()
    map_cost(books, "fixed", account="premises")
    map_cost(books, "fixed", subtype="amortisation")
    map_cost(books, "variable", account="freight")
    period = FIXTURE["books"]["period"]
    body = evaluate_period(
        books["org"], "inventory", dt.date.fromisoformat(period["from"]),
        dt.date.fromisoformat(period["to"]),
    )  # fmt: skip
    got = {k.rsplit(".", 1)[1]: v["value"] for k, v in body["kpis"].items()}
    assert got == FIXTURE["books"]["expected"]
