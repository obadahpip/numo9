"""H-11-T05: Numo9's default reorder formulas are seeded at platform scope, approved and labelled
"Numo9 default — replace with client formula"; seeding is idempotent and validates the spec."""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.apps import apps

from numo9.formulas import services
from numo9.formulas.models import DEFAULT_SOURCE_NOTE, Formula, FormulaStatus
from numo9.formulas.seeding import DEFAULTS, DefaultFormula, seed, seed_declared
from numo9.formulas.validation import FormulaInvalid
from numo9.inventory.eoq_formulas import EOQ_KEY, REORDER_POINT_KEY, SAFETY_STOCK_KEY

pytestmark = pytest.mark.django_db

EXPECTED = {
    EOQ_KEY: "sqrt(2*D*S/H)",
    SAFETY_STOCK_KEY: "z*sigma_d*sqrt(L)",
    REORDER_POINT_KEY: "d*L + SS",
}


def test_defaults_are_seeded_approved_at_platform_scope() -> None:
    rows = {f.key: f for f in Formula.objects.filter(key__in=EXPECTED)}
    assert set(rows) == set(EXPECTED)
    for key, expression in EXPECTED.items():
        row = rows[key]
        assert row.expression == expression
        assert (row.scope, row.version, row.status) == ("platform", 1, FormulaStatus.APPROVED)
        assert row.is_default and row.source_note == DEFAULT_SOURCE_NOTE
        assert row.source_note == "Numo9 default — replace with client formula"
        assert row.approved_at is not None and row.created_by is None
        assert row.organisation is None and row.practice is None
    assert set(EXPECTED) <= set(DEFAULTS)  # declared: re-seeded after a flush


def test_seeded_defaults_resolve_and_evaluate_the_fixtures() -> None:
    eoq = services.evaluate_formula(EOQ_KEY, {"D": 1200, "S": 50, "H": 2})
    assert eoq.value.quantize(Decimal("0.01")) == Decimal("244.95")
    assert eoq.formula.is_default
    ss = services.evaluate_formula(SAFETY_STOCK_KEY, {"z": "1.645", "sigma_d": 3, "L": 9})
    assert ss.value == Decimal("14.805")
    rop = services.evaluate_formula(REORDER_POINT_KEY, {"d": 2, "L": 10, "SS": 5})
    assert rop.value == 25


def test_seeding_is_idempotent_and_recreates_a_missing_default() -> None:
    assert seed_declared(apps) == []
    Formula.objects.filter(key=REORDER_POINT_KEY).update(status="draft", approved_at=None)
    Formula.objects.filter(key=REORDER_POINT_KEY).delete()
    assert seed_declared(apps) == [REORDER_POINT_KEY]
    assert Formula.objects.filter(key=REORDER_POINT_KEY, status="approved").count() == 1


def test_an_invalid_default_fails_loudly() -> None:
    bad = DefaultFormula(
        key="tests.bad", name="Bad", expression="a*b", inputs=[{"name": "a", "sample": 1}]
    )
    with pytest.raises(FormulaInvalid):
        seed(apps, [bad])
    assert not Formula.objects.filter(key="tests.bad").exists()
