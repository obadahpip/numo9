"""H-12-T03: the margin formula keys are seeded in the Formula Registry as Numo9 defaults
(platform scope, approved, "Numo9 default — replace with client formula"), evaluate on their
samples, and a client version replaces the default by resolution."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from django.apps import apps

from numo9.formulas import services
from numo9.formulas.models import DEFAULT_SOURCE_NOTE, Formula, FormulaStatus
from numo9.formulas.seeding import DEFAULTS, seed_declared
from numo9.inventory.pricing_formulas import CM_KEY, CM_RATIO_KEY, GM_PCT_KEY
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db

EXPECTED = {CM_KEY: "R - C - V", CM_RATIO_KEY: "CM / R", GM_PCT_KEY: "(R - C) / R * 100"}


def test_margin_defaults_are_seeded_approved_at_platform_scope() -> None:
    rows = {f.key: f for f in Formula.objects.filter(key__in=EXPECTED)}
    assert set(rows) == set(EXPECTED)
    for key, expression in EXPECTED.items():
        row = rows[key]
        assert row.expression == expression
        assert (row.scope, row.version, row.status) == ("platform", 1, FormulaStatus.APPROVED)
        assert row.is_default and row.source_note == DEFAULT_SOURCE_NOTE
        assert row.organisation is None and row.practice is None
    assert set(EXPECTED) <= set(DEFAULTS)  # declared: re-seeded after a flush
    assert {rows[k].output_unit for k in EXPECTED} == {"CAD", "ratio", "%"}


def test_margin_defaults_evaluate_the_wireframe_totals() -> None:
    cm = services.evaluate_formula(CM_KEY, {"R": "121500", "C": "66510", "V": "15660"})
    assert cm.value == Decimal("39330")
    ratio = services.evaluate_formula(CM_RATIO_KEY, {"CM": "39330", "R": "121500"})
    assert ratio.value.quantize(Decimal("0.0001")) == Decimal("0.3237")
    gm = services.evaluate_formula(GM_PCT_KEY, {"R": "121500", "C": "66510"})
    assert gm.value.quantize(Decimal("0.01")) == Decimal("45.26")
    # Negative revenue / COGS are accepted by the contribution margin (credit notes).
    assert services.evaluate_formula(CM_KEY, {"R": "-20", "C": "-5", "V": "0"}).value == -15


def test_reseeding_is_idempotent_and_a_client_version_replaces_the_default() -> None:
    assert seed_declared(apps) == []
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    services.approve(
        services.create_draft(
            key=CM_KEY,
            organisation=org,
            name="Client CM",
            expression="R - C - V - 0",
            inputs=[{"name": n, "label": n, "unit": "CAD", "sample": "1"} for n in ("R", "C", "V")],
            output_unit="CAD",
            effective_from=dt.date(2026, 1, 1),
        ),
        system=True,
    )
    chosen = services.require(CM_KEY, organisation=org, on=dt.date(2026, 6, 1))
    assert (chosen.scope, chosen.is_default) == ("organisation", False)
    assert services.require(CM_KEY, on=dt.date(2026, 6, 1)).is_default
