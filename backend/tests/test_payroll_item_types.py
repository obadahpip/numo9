"""N-03-T02 — ``PayItemType``: category, treatment flags, calculation method, GL account, T4 box /
code, RL-1 box; ``PayRunItem.item_type`` beside its code; the reimbursement kind.

Acceptance: migration (payroll 0009 applies; the model works). Also: row-level security, the
pay-run item kind each category takes (cash vs non-cash benefit), validation codes, database
checks, a code unique per organisation among live types, audit, PROTECT from run items, the
reimbursement kind paid with the net pay and posted to its account.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError

from numo9.audit.models import AuditEvent
from numo9.payroll.glmap import targets
from numo9.payroll.models import (
    CalcMethod,
    GLPurpose,
    PayItemCategory,
    PayItemKind,
    PayItemType,
    PayRunItem,
    PercentBase,
)
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_run_helpers import line, run, schedule
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def item_type(org: Organisation, **fields: Any) -> PayItemType:
    values: dict[str, Any] = {
        "code": "overtime",
        "name": "Overtime 1.5×",
        "category": PayItemCategory.EARNING,
        "calc_method": CalcMethod.HOURS,
        "multiplier": Decimal("1.5"),
        "taxable_federal": True,
        "taxable_provincial": True,
        "taxable_quebec": True,
        "pensionable": True,
        "insurable": True,
        "qpip_insurable": True,
        "vacationable": True,
        "t4_box": "14",
        "rl1_box": "A",
        **fields,
    }
    with org_context(org):
        row = PayItemType(organisation=org, **values)
        row.full_clean()
        row.save()
        return row


def test_migration_applied_with_row_level_security() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class "
            "WHERE relname = 'payroll_payitemtype'"
        )
        assert cursor.fetchone() == (True, True)


def test_kind_follows_the_category(org: Organisation) -> None:
    def kind(category: str, **fields: Any) -> str:
        return PayItemType(category=category, **fields).kind

    assert kind(PayItemCategory.EARNING) == PayItemKind.EARNING
    assert kind(PayItemCategory.PRE_TAX_DEDUCTION) == PayItemKind.DEDUCTION
    assert kind(PayItemCategory.POST_TAX_DEDUCTION) == PayItemKind.DEDUCTION
    assert kind(PayItemCategory.TAXABLE_BENEFIT, non_cash=True) == PayItemKind.BENEFIT
    # A cash taxable benefit (an allowance) is paid like an earning.
    assert kind(PayItemCategory.TAXABLE_BENEFIT, non_cash=False) == PayItemKind.EARNING
    assert kind(PayItemCategory.REIMBURSEMENT) == PayItemKind.REIMBURSEMENT
    assert kind(PayItemCategory.EMPLOYER_CONTRIBUTION) == PayItemKind.EMPLOYER


def test_saved_with_its_treatment_and_audited(org: Organisation) -> None:
    row = item_type(org, code=" Overtime ", t4_box=" 14 ", rl1_box="a")
    assert (row.code, row.t4_box, row.rl1_box) == ("overtime", "14", "A")
    assert row.is_taxable and not row.is_system and row.active
    with org_context(org):
        actions = list(
            AuditEvent.objects.filter(object_id=str(row.public_id)).values_list("action", flat=True)
        )
    assert actions == ["payroll.payitemtype.created"]


def test_clean_codes(org: Organisation) -> None:
    item_type(org)
    with org_context(org):
        bad = PayItemType(
            organisation=org,
            code="OVERTIME",
            name="  ",
            category=PayItemCategory.EARNING,
            calc_method=CalcMethod.PERCENT,
            multiplier=Decimal("0"),
            t4_box="14",
            not_reported=True,
        )
        with pytest.raises(ValidationError) as caught:
            bad.full_clean()
    codes = {f: [e.code for e in errs] for f, errs in caught.value.error_dict.items()}
    assert "payroll.item_type.name" in codes["name"]
    assert codes["code"] == ["payroll.item_type.code_taken"]
    assert codes["percent_base"] == ["payroll.item_type.percent_base"]
    assert "payroll.item_type.multiplier" in codes["multiplier"]
    assert codes["not_reported"] == ["payroll.item_type.reported_and_not"]
    with org_context(org):
        formula = PayItemType(
            organisation=org,
            code="car",
            name="Car",
            category=PayItemCategory.TAXABLE_BENEFIT,
            calc_method=CalcMethod.FORMULA,
            percent_base=PercentBase.ITEM_TYPE,
        )
        with pytest.raises(ValidationError) as caught:
            formula.full_clean()
    assert {"formula", "base_type"} <= set(caught.value.error_dict)


@pytest.mark.parametrize(
    "fields",
    [
        {"category": "bonus"},
        {"calc_method": "magic"},
        {"multiplier": Decimal("0")},
        {"calc_method": CalcMethod.PERCENT, "percent_base": ""},
        {"calc_method": CalcMethod.FORMULA, "formula": ""},
        {"percent_base": PercentBase.ITEM_TYPE, "base_type": None},
        {"not_reported": True, "rl1_box": "A"},
    ],
)
def test_database_checks(org: Organisation, fields: dict[str, Any]) -> None:
    values: dict[str, Any] = {
        "code": "x",
        "name": "X",
        "category": PayItemCategory.EARNING,
        **fields,
    }
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        PayItemType(organisation=org, **values).save()


def test_code_unique_among_live_types_per_organisation(org: Organisation) -> None:
    first = item_type(org)
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        PayItemType(
            organisation=org, code="OVERTIME", name="Again", category=PayItemCategory.EARNING
        ).save()
    with org_context(org):
        first.soft_delete()
    item_type(org)  # the archived one makes room
    other = Organisation.objects.create(name="Other Co.")
    item_type(other)  # another organisation has its own codes


def test_run_items_link_their_type_which_is_protected(org: Organisation) -> None:
    overtime = item_type(org)
    pay_run = run(org, schedule(org))
    row = line(pay_run, worker(org), [(PayItemKind.EARNING, "overtime", "375.00")])
    with org_context(org):
        item = PayRunItem.objects.get(line=row)
        item.item_type = overtime
        item.save()
        assert list(overtime.run_items.all()) == [item]
        with pytest.raises(ProtectedError):
            overtime.delete()


def test_reimbursement_is_paid_with_net_pay_but_not_gross(org: Organisation) -> None:
    pay_run = run(org, schedule(org))
    row = line(
        pay_run,
        worker(org),
        [
            (PayItemKind.EARNING, "salary", "2000.00"),
            (PayItemKind.STATUTORY, "income_tax", "300.00"),
            (PayItemKind.REIMBURSEMENT, "mileage", "45.60"),
        ],
    )
    assert (row.gross, row.employee_deductions, row.net) == (
        Decimal("2000.00"),
        Decimal("300.00"),
        Decimal("1745.60"),
    )
    with org_context(org):
        item = PayRunItem.objects.get(line=row, code="mileage")
    target = targets(item)
    assert (target.debit, target.credit) == (GLPurpose.GROSS_WAGES, None)
