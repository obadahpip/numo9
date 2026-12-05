"""H-13-T04 — KpiDefinition (formula key, data-source bindings, display unit, direction, group)
and KpiThreshold (organisation): the migration applies, the rules hold."""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from numo9.audit.models import AuditEvent
from numo9.kpis.models import KpiDefinition, KpiThreshold
from numo9.kpis.registry import (
    GROUPS,
    KpiGroup,
    KpiRegistryError,
    KpiSpec,
    check_spec,
    get_group,
)
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db
D = Decimal


def definition(key: str = "kpi.inventory.tests_margin", **fields: object) -> KpiDefinition:
    values: dict[str, object] = {
        "group": "inventory", "section": "profitability", "name": "Test margin",
        "formula_key": key, "bindings": {"R": "revenue", "C": "cogs"}, "unit": "percent",
        "decimals": 1, "direction": "higher_better",
    }  # fmt: skip
    values.update(fields)
    return KpiDefinition.objects.create(key=key, **values)


def test_inventory_group_and_spec_checks() -> None:
    group = get_group("inventory")
    assert group.feature == "inventory.analytics.read"
    assert group.section_codes() == ["profitability", "efficiency", "risk"]
    with pytest.raises(KpiRegistryError):
        get_group("payroll")
    good = KpiSpec(
        "kpi.inventory.x", "inventory", "risk", "X", "", "kpi.inventory.x", {"R": "revenue"}
    )
    check_spec(good)
    for bad in (
        KpiSpec("kpi.inventory.x", "inventory", "liquidity", "X", "", "f"),  # unknown section
        KpiSpec("kpi.finance.x", "inventory", "risk", "X", "", "f"),  # key outside its group
        KpiSpec("kpi.inventory.x", "inventory", "risk", "X", "", "f", {"Q": "select 1"}),  # no SQL
        KpiSpec("kpi.inventory.x", "inventory", "risk", "X", "", "f", unit="furlongs"),
        KpiSpec("kpi.inventory.x", "inventory", "risk", "X", "", "f", direction="sideways"),
    ):
        with pytest.raises(KpiRegistryError):
            check_spec(bad)


def test_another_group_can_be_declared() -> None:
    try:
        GROUPS["tests"] = KpiGroup("tests", "Tests", "finance.loans.read", (("liquidity", "L"),))
        check_spec(
            KpiSpec("kpi.tests.cash", "tests", "liquidity", "Cash", "", "f", {"R": "revenue"})
        )
    finally:
        GROUPS.pop("tests", None)


def test_definition_rules() -> None:
    made = definition()
    made.full_clean()
    assert made.higher_is_better
    made.bindings = {"R": "free_sql"}
    with pytest.raises(ValidationError):
        made.full_clean()
    with transaction.atomic(), pytest.raises(IntegrityError):
        definition(key="kpi.inventory.tests_bad", unit="furlongs")
    with transaction.atomic(), pytest.raises(IntegrityError):
        definition()  # key unique


def test_threshold_status_both_directions_and_audit() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    up = definition()
    down = definition("kpi.inventory.tests_days", unit="days", direction="lower_better")
    with org_context(org):
        margin = KpiThreshold.objects.create(organisation=org, kpi=up, target=D(35), alert=D(30))
        days = KpiThreshold.objects.create(organisation=org, kpi=down, target=D(60), alert=D(90))
        assert [margin.status(D(v)) for v in ("35", "32.5", "30", "12")] == [
            "on_target", "watch", "alert", "alert",
        ]  # fmt: skip
        assert [days.status(D(v)) for v in ("45", "60", "75", "90")] == [
            "on_target", "on_target", "watch", "alert",
        ]  # fmt: skip
        assert margin.status(None) is None
        assert AuditEvent.objects.filter(action__startswith="kpis.kpithreshold").count() == 2
        with transaction.atomic(), pytest.raises(IntegrityError):
            KpiThreshold.objects.create(organisation=org, kpi=up, target=D(40), alert=D(20))
        with transaction.atomic(), pytest.raises(IntegrityError):
            KpiThreshold.objects.create(organisation=org, kpi=down, target=D(1), alert=D(1))
