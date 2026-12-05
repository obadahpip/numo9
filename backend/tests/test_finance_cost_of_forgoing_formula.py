"""FN-04-T04: the default finance.cost_of_forgoing_discount formula is registered in the Formula
Registry — (d/(1-d))*(365/(N-D)), platform scope, approved, "Numo9 default";
2/10 net 30 → 37.24 %."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

import pytest
from django.apps import apps

from numo9.finance.formula_defaults import COST_OF_FORGOING_KEY
from numo9.formulas import services
from numo9.formulas.evaluator import FormulaError
from numo9.formulas.models import DEFAULT_SOURCE_NOTE, Formula, FormulaStatus
from numo9.formulas.seeding import DEFAULTS, seed_declared

pytestmark = pytest.mark.django_db


def _pct(value: Decimal) -> Decimal:
    return (value * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def test_default_is_seeded_approved_at_platform_scope() -> None:
    row = Formula.objects.get(key=COST_OF_FORGOING_KEY)
    assert row.expression == "(d/(1-d))*(365/(N-D))"
    assert (row.scope, row.version, row.status) == ("platform", 1, FormulaStatus.APPROVED)
    assert row.is_default and row.source_note == DEFAULT_SOURCE_NOTE
    assert row.organisation is None and row.practice is None
    assert [i["name"] for i in row.inputs] == ["d", "N", "D"]
    assert row.output_unit == "ratio/year"
    assert COST_OF_FORGOING_KEY in DEFAULTS  # declared: re-seeded after a flush


def test_two_ten_net_thirty_is_37_24_percent() -> None:
    result = services.evaluate_formula(COST_OF_FORGOING_KEY, {"d": "0.02", "N": 30, "D": 10})
    assert _pct(result.value) == Decimal("37.24")
    assert result.formula.is_default


@pytest.mark.parametrize(
    ("d", "n", "days", "expected"),
    [
        ("0.01", 30, 10, "18.43"),  # 1/10 net 30
        ("0.02", 60, 10, "14.90"),  # 2/10 net 60
        ("0.03", 45, 15, "37.63"),  # 3/15 net 45
    ],
)
def test_other_terms(d: str, n: int, days: int, expected: str) -> None:
    result = services.evaluate_formula(COST_OF_FORGOING_KEY, {"d": d, "N": n, "D": days})
    assert _pct(result.value) == Decimal(expected)


def test_out_of_range_discount_is_refused() -> None:
    with pytest.raises(FormulaError):
        services.evaluate_formula(COST_OF_FORGOING_KEY, {"d": "1", "N": 30, "D": 10})


def test_reseeding_is_idempotent() -> None:
    assert COST_OF_FORGOING_KEY not in seed_declared(apps)
    assert Formula.objects.filter(key=COST_OF_FORGOING_KEY).count() == 1
