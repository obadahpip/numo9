"""N-03-T05 — validation of pay item types: every taxable benefit has its box / code; flag
combinations make sense (a reimbursement can't be taxable…).

Acceptance (unit): an invalid combination is rejected. Each rule is checked with its code, and
the seeded system types pass every rule.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.core.exceptions import ValidationError

from numo9.payroll.item_rules import treatment_errors
from numo9.payroll.item_seed import ensure_system_item_types
from numo9.payroll.models import PayItemCategory, PayItemType
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db

C = PayItemCategory
TAX = {"taxable_federal": True, "taxable_provincial": True, "taxable_quebec": True}


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def codes(org: Organisation, **fields: Any) -> set[str]:
    values: dict[str, Any] = {"code": "x", "name": "X", "category": C.EARNING, **fields}
    with org_context(org):
        row = PayItemType(organisation=org, **values)
        try:
            row.full_clean()
        except ValidationError as error:
            return {e.code for errs in error.error_dict.values() for e in errs if e.code}
    return set()


def test_seeded_system_types_pass_every_rule(org: Organisation) -> None:
    for row in ensure_system_item_types(org):
        assert treatment_errors(row) == [], row.code


def test_valid_custom_types(org: Organisation) -> None:
    assert codes(org, **TAX, pensionable=True, insurable=True, t4_box="14", rl1_box="A") == set()
    assert codes(org, category=C.REIMBURSEMENT, not_reported=True) == set()
    assert codes(org, category=C.REIMBURSEMENT) == set()  # nothing to report: fine
    assert (
        codes(
            org,
            category=C.TAXABLE_BENEFIT,
            **TAX,
            pensionable=True,
            non_cash=True,
            t4_box="14",
            t4_code="40",
            rl1_box="L",
        )
        == set()
    )
    assert codes(org, category=C.POST_TAX_DEDUCTION, not_reported=True) == set()


def test_reimbursement_cannot_be_taxable_or_reported(org: Organisation) -> None:
    assert "payroll.item_type.reimbursement_taxed" in codes(
        org, category=C.REIMBURSEMENT, taxable_federal=True, t4_box="14"
    )
    assert "payroll.item_type.reimbursement_taxed" in codes(
        org, category=C.REIMBURSEMENT, insurable=True
    )
    assert "payroll.item_type.reimbursement_reported" in codes(
        org, category=C.REIMBURSEMENT, t4_code="40"
    )


def test_taxable_benefit_needs_its_box_and_code(org: Organisation) -> None:
    benefit = {"category": C.TAXABLE_BENEFIT, **TAX, "non_cash": True, "pensionable": True}
    assert "payroll.item_type.unreported" in codes(org, **benefit)
    assert "payroll.item_type.benefit_code" in codes(org, **benefit, t4_box="14", rl1_box="L")
    assert "payroll.item_type.unreported" in codes(org, **benefit, t4_box="14", t4_code="40")
    # Taxable in Québec only: the RL-1 box is enough.
    assert (
        codes(org, category=C.TAXABLE_BENEFIT, taxable_quebec=True, non_cash=True, rl1_box="J")
        == set()
    )
    # A taxable earning needs a box too.
    assert "payroll.item_type.unreported" in codes(org, taxable_federal=True)


def test_non_cash_rules(org: Organisation) -> None:
    benefit = {
        "category": C.TAXABLE_BENEFIT,
        **TAX,
        "t4_box": "14",
        "t4_code": "40",
        "rl1_box": "L",
    }
    assert "payroll.item_type.non_cash_insurable" in codes(
        org, **benefit, non_cash=True, insurable=True
    )
    assert "payroll.item_type.cash_pay_rule" in codes(org, **benefit, insurable_with_cash_pay=True)
    assert "payroll.item_type.non_cash_category" in codes(org, non_cash=True, not_reported=True)


def test_deduction_rules(org: Organisation) -> None:
    assert "payroll.item_type.deduction_flags" in codes(
        org, category=C.PRE_TAX_DEDUCTION, **TAX, pensionable=True, not_reported=True
    )
    assert "payroll.item_type.pre_tax_reduces" in codes(
        org, category=C.PRE_TAX_DEDUCTION, not_reported=True
    )
    assert "payroll.item_type.post_tax_flags" in codes(
        org, category=C.POST_TAX_DEDUCTION, taxable_federal=True, not_reported=True
    )
    assert "payroll.item_type.employer_vacationable" in codes(
        org, category=C.EMPLOYER_CONTRIBUTION, vacationable=True, not_reported=True
    )


def test_reporting_choice_and_unknown_boxes(org: Organisation) -> None:
    assert "payroll.item_type.reporting" in codes(org, category=C.POST_TAX_DEDUCTION)
    assert "payroll.item_type.unknown_box" in codes(org, category=C.POST_TAX_DEDUCTION, t4_box="99")
    # 40 is an other-information code, not a box; W is an RL-1 box, not a T4 one.
    assert "payroll.item_type.unknown_box" in codes(org, **TAX, t4_box="40", rl1_box="A")
    assert "payroll.item_type.unknown_box" in codes(org, **TAX, t4_box="14", rl1_box="Z")


def test_formula_category(org: Organisation) -> None:
    assert "payroll.item_type.formula_category" in codes(
        org, calc_method="formula", formula="automobile", not_reported=True
    )
    assert "payroll.item_type.formula_category" in codes(
        org,
        category=C.TAXABLE_BENEFIT,
        **TAX,
        non_cash=True,
        t4_box="14",
        t4_code="40",
        rl1_box="L",
        calc_method="formula",
        formula="eht",
    )


def test_system_types_keep_their_treatment(org: Organisation) -> None:
    ensure_system_item_types(org)
    with org_context(org):
        life = PayItemType.objects.get(code="group_term_life")
        life.name = "Life insurance (Sun Life)"
        life.full_clean()  # the name may change
        life.save()
        life.t4_code = "30"
        with pytest.raises(ValidationError) as caught:
            life.full_clean()
    assert caught.value.error_dict["t4_code"][0].code == "payroll.item_type.system_locked"


def test_base_type_of_another_organisation(org: Organisation) -> None:
    other = Organisation.objects.create(name="Other Co.")
    ensure_system_item_types(other)
    with org_context(other):
        rrsp = PayItemType.objects.get(code="rrsp")
    found = codes(
        org,
        category=C.EMPLOYER_CONTRIBUTION,
        calc_method="percent",
        percent_base="item_type",
        base_type=rrsp,
        not_reported=True,
    )
    assert "payroll.item_type.base_type" in found
