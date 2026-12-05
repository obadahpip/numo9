"""H-13-T05 — the starter KPI set is seeded with default formulas and the "Numo9 default" flag."""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.apps import apps

from numo9.formulas.models import DEFAULT_SOURCE_NOTE, Formula
from numo9.formulas.services import evaluate_version, resolve
from numo9.kpis.defaults import SPECS
from numo9.kpis.models import KpiDefinition
from numo9.kpis.registry import seed

pytestmark = pytest.mark.django_db
STARTER = [
    "gross_margin_pct", "contribution_margin_pct", "gmroi", "inventory_turnover", "dio",
    "sell_through_pct", "stockout_rate_pct", "break_even_units", "margin_of_safety_pct",
]  # fmt: skip


def test_starter_definitions_are_seeded() -> None:
    rows = list(KpiDefinition.objects.filter(group="inventory").order_by("position"))
    assert [r.key for r in rows] == [f"kpi.inventory.{k}" for k in STARTER]
    assert all(r.is_default and r.active for r in rows)
    sections = {r.key.rsplit(".", 1)[1]: r.section for r in rows}
    assert [k for k, s in sections.items() if s == "risk"] == STARTER[6:]
    for row in rows:
        row.full_clean()  # bindings name catalogue sources only


def test_each_kpi_has_an_approved_numo9_default_formula() -> None:
    for row in KpiDefinition.objects.filter(group="inventory"):
        formula = resolve(row.formula_key)
        assert formula is not None, row.key
        assert (formula.scope, formula.version, formula.status) == ("platform", 1, "approved")
        assert formula.is_default and formula.source_note == DEFAULT_SOURCE_NOTE
        assert set(formula.variables) == set(row.bindings), row.key  # every input is bound


def test_default_formulas_on_their_samples() -> None:
    results = {
        row.key.rsplit(".", 1)[1]: evaluate_version(
            resolve(row.formula_key),  # type: ignore[arg-type]
            {i["name"]: i["sample"] for i in resolve(row.formula_key).inputs},  # type: ignore[union-attr]
        ).value
        for row in KpiDefinition.objects.filter(group="inventory")
    }
    assert round(results["gross_margin_pct"], 4) == Decimal("38.3996")  # 95,350 ÷ 248,310
    assert round(results["inventory_turnover"], 4) == Decimal("1.8429")
    assert round(results["break_even_units"], 2) == Decimal("2824.99")  # 52,000 ÷ (77,310 ÷ 4,200)


def test_seed_is_idempotent_and_keeps_rows() -> None:
    before = KpiDefinition.objects.count(), Formula.objects.filter(key__startswith="kpi.").count()
    assert seed(apps, SPECS) == []
    row = KpiDefinition.objects.get(key="kpi.inventory.dio")
    row.name = "Changed by hand"
    row.save()
    seed(apps, SPECS)  # a Numo9 default's display fields come back from the spec
    row.refresh_from_db()
    assert row.name == "Days inventory outstanding"
    after = KpiDefinition.objects.count(), Formula.objects.filter(key__startswith="kpi.").count()
    assert before == after
