"""N-03-T04 — system pay item types seeded per organisation with their tax treatment flags.

Acceptance (integration): the seeds load per organisation on Payroll activation. Also: the card's
list (regular, overtime 1.5×, double time, vacation pay, statutory holiday pay, commission, bonus,
retroactive pay, RRSP, union dues box 44, charitable donations box 46, group term life code 40
non-cash, automobile code 34, housing code 30, allowances code 40, employer EHT / WCB) with their
treatment, seeding once (an archived system type isn't recreated; an organisation's own code is
kept), French names while the seeded name is unchanged, the handler registered for Payroll.
"""

from __future__ import annotations

import pytest
from django.utils.translation import override

from numo9.entitlements.activation import activated, handlers_for
from numo9.payroll.item_seed import (
    SYSTEM_TYPES,
    display_name,
    ensure_system_item_types,
    seed_on_activation,
)
from numo9.payroll.models import PayItemCategory, PayItemKind, PayItemType
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def types(org: Organisation) -> dict[str, PayItemType]:
    with org_context(org):
        return {t.code: t for t in PayItemType.objects.filter(deleted_at__isnull=True)}


def test_seeded_on_payroll_activation(org: Organisation) -> None:
    assert seed_on_activation in handlers_for("payroll")
    assert types(org) == {}
    activated(org, ["payroll"])
    seeded = types(org)
    assert set(seeded) == {t["code"] for t in SYSTEM_TYPES}
    assert all(t.is_system and t.active for t in seeded.values())
    other = Organisation.objects.create(name="Other Co.")
    assert types(other) == {}  # per organisation


def test_card_list_with_treatment(org: Organisation) -> None:
    ensure_system_item_types(org)
    t = types(org)
    expected = {
        "salary", "hourly", "overtime", "double_time", "vacation_pay", "stat_holiday_pay",
        "commission", "bonus", "retro_pay", "rrsp", "union_dues", "charitable_donations",
        "group_term_life", "automobile", "housing", "allowance", "eht", "workers_comp",
    }  # fmt: skip
    assert expected <= set(t)
    earning = t["overtime"]
    assert earning.multiplier == 1.5 and t["double_time"].multiplier == 2
    assert (earning.taxable_federal, earning.pensionable, earning.insurable) == (True, True, True)
    assert (
        earning.vacationable and not t["bonus"].vacationable and not t["vacation_pay"].vacationable
    )
    assert (t["commission"].t4_box, t["commission"].t4_code, t["commission"].rl1_box) == (
        "14",
        "42",
        "M",
    )
    assert t["union_dues"].t4_box == "44" and t["union_dues"].taxable_federal  # reduces tax
    assert t["union_dues"].category == PayItemCategory.PRE_TAX_DEDUCTION
    assert t["charitable_donations"].t4_box == "46"
    assert t["charitable_donations"].category == PayItemCategory.POST_TAX_DEDUCTION
    assert t["rrsp"].not_reported and t["rrsp"].kind == PayItemKind.DEDUCTION
    life = t["group_term_life"]
    assert (life.t4_box, life.t4_code, life.non_cash) == ("14", "40", True)
    assert life.pensionable and not life.insurable and life.kind == PayItemKind.BENEFIT
    assert t["automobile"].t4_code == "34" and t["automobile"].rl1_box == "W"
    assert t["housing"].t4_code == "30" and t["housing"].insurable_with_cash_pay
    allowance = t["allowance"]
    assert allowance.t4_code == "40" and allowance.insurable and allowance.kind == "earning"
    assert t["eht"].kind == PayItemKind.EMPLOYER and t["eht"].not_reported
    assert t["workers_comp"].formula == "workers_comp"
    qc = t["qc_private_health"]
    assert qc.taxable_quebec and not qc.taxable_federal and qc.rl1_box == "J" and not qc.t4_box
    assert t["expense_reimbursement"].kind == PayItemKind.REIMBURSEMENT


def test_seeding_once_keeps_archived_and_own_codes(org: Organisation) -> None:
    with org_context(org):
        PayItemType.objects.create(
            organisation=org, code="bonus", name="Our bonus", category="earning", t4_box="14"
        )
    created = ensure_system_item_types(org)
    assert "bonus" not in {t.code for t in created}
    assert not types(org)["bonus"].is_system
    with org_context(org):
        types(org)["automobile"].soft_delete()
    assert ensure_system_item_types(org) == []
    assert "automobile" not in types(org)


def test_display_name_in_french_until_renamed(org: Organisation) -> None:
    ensure_system_item_types(org)
    life = types(org)["group_term_life"]
    assert life.name == "Group term life insurance"
    with override("fr-ca"):
        assert display_name(life) == "Assurance-vie collective temporaire"
    with org_context(org):
        life.name = "Life insurance (Sun)"
        life.save()
    with override("fr-ca"):
        assert display_name(life) == "Life insurance (Sun)"
