"""N-02-T09 — payroll GL mapping (``PayrollGLMap``): gross wages expense by department, each
liability control account, net pay clearing / bank.

Acceptance: a missing mapping blocks posting with a message. Also: fallback to the chart's system
accounts, department rows before the default row, employer contributions falling back to gross
wages, item targets (earning, statutory, deduction, employer, benefit, explicit account, unknown
code), validation of account types, DB constraints, audit, row-level security.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction

from numo9.audit.models import AuditEvent
from numo9.ledger.models import Account
from numo9.ledger.template import load_template
from numo9.payroll.glmap import (
    GLMappingMissing,
    account_for,
    assert_mapped,
    find_account,
    problems,
    targets,
)
from numo9.payroll.models import GLPurpose, PayItemKind, PayrollGLMap, PayRunItem
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_run_helpers import MAYA_ITEMS, line, run, schedule
from tests.people_helpers import department, worker

pytestmark = pytest.mark.django_db
P = GLPurpose


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    load_template(org, "ON")
    with org_context(org):
        accounts = {a.code: a for a in Account.objects.all()}
    return {"org": org, "accounts": accounts, "whs": department(org, "WHS", "Warehouse")}


def mapping(ctx: dict[str, Any], purpose: str, code: str, dept: Any = None) -> PayrollGLMap:
    with org_context(ctx["org"]):
        row = PayrollGLMap(
            organisation=ctx["org"],
            purpose=purpose,
            account=ctx["accounts"][code],
            department=dept,
        )
        row.full_clean()
        row.save()
        return row


def test_liabilities_fall_back_to_system_accounts(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    with org_context(org):
        found = {p: account_for(org, p).code for p in (P.CPP_PAYABLE, P.EI_PAYABLE)}
        assert found == {P.CPP_PAYABLE: "2210", P.EI_PAYABLE: "2220"}
        assert account_for(org, P.INCOME_TAX_PAYABLE).code == "2230"
        assert account_for(org, P.NET_PAY_CLEARING).code == "2200"  # wages payable
        assert find_account(org, P.GROSS_WAGES) is None  # no system account: must be mapped
        assert find_account(org, P.QUEBEC_TAX_PAYABLE) is None


def test_missing_mapping_blocks_posting_with_a_message(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    pay_run = run(org, schedule(org))
    line(pay_run, worker(org), MAYA_ITEMS, department=ctx["whs"])
    with org_context(org):
        with pytest.raises(GLMappingMissing) as caught:
            assert_mapped(pay_run)
        error = caught.value
        assert error.code == "payroll.glmap.missing"
        assert error.message % error.params == (
            "No account is mapped for “Gross wages expense” (Warehouse). Map it in Payroll "
            "settings › GL mapping."
        )
        assert len(problems(pay_run)) == 1  # employer contributions follow gross wages
        mapping(ctx, P.GROSS_WAGES, "6300")
        assert_mapped(pay_run)  # the default row covers the Warehouse
        assert problems(pay_run) == []


def test_department_rows_before_the_default(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    mapping(ctx, P.GROSS_WAGES, "6300")
    mapping(ctx, P.GROSS_WAGES, "5030", ctx["whs"])
    ops = department(org, "OPS", "Operations")
    with org_context(org):
        assert account_for(org, P.GROSS_WAGES, ctx["whs"]).code == "5030"
        assert account_for(org, P.GROSS_WAGES, ops).code == "6300"
        assert account_for(org, P.EMPLOYER_CONTRIBUTIONS, ctx["whs"]).code == "5030"
        mapping(ctx, P.EMPLOYER_CONTRIBUTIONS, "6300", ctx["whs"])
        assert account_for(org, P.EMPLOYER_CONTRIBUTIONS, ctx["whs"]).code == "6300"


def test_item_targets(ctx: dict[str, Any]) -> None:
    org = ctx["org"]

    def item(kind: str, code: str, account: Any = None) -> PayRunItem:
        return PayRunItem(kind=kind, code=code, amount=Decimal("1"), account=account)

    assert targets(item(PayItemKind.EARNING, "salary")).debit == P.GROSS_WAGES
    assert targets(item(PayItemKind.STATUTORY, "cpp2")).credit == P.CPP_PAYABLE
    assert targets(item(PayItemKind.STATUTORY, "quebec_tax")).credit == P.QUEBEC_TAX_PAYABLE
    assert targets(item(PayItemKind.DEDUCTION, "union_dues")).credit == P.DEDUCTIONS_PAYABLE
    employer = targets(item(PayItemKind.EMPLOYER, "ei_employer"))
    assert (employer.debit, employer.credit) == (P.EMPLOYER_CONTRIBUTIONS, P.EI_PAYABLE)
    assert targets(item(PayItemKind.BENEFIT, "group_term_life")) == targets(
        item(PayItemKind.BENEFIT, "anything")
    )  # not posted
    with org_context(org):
        own = ctx["accounts"]["2250"]
        assert targets(item(PayItemKind.STATUTORY, "garnishment", own)).credit_account == own
        for kind in (PayItemKind.STATUTORY, PayItemKind.EMPLOYER):
            with pytest.raises(GLMappingMissing) as caught:
                targets(item(kind, "mystery"))
            assert caught.value.code == "payroll.glmap.unknown_code"


@pytest.mark.parametrize(
    ("purpose", "code", "dept", "rule"),
    [
        (P.GROSS_WAGES, "2210", False, "payroll.glmap.account_type"),  # a liability
        (P.CPP_PAYABLE, "6300", False, "payroll.glmap.account_type"),  # an expense
        (P.NET_PAY_CLEARING, "6300", False, "payroll.glmap.account_type"),
        (P.CPP_PAYABLE, "2210", True, "payroll.glmap.department"),
    ],
)
def test_validation(ctx: dict[str, Any], purpose: str, code: str, dept: bool, rule: str) -> None:
    with org_context(ctx["org"]):
        row = PayrollGLMap(
            organisation=ctx["org"],
            purpose=purpose,
            account=ctx["accounts"][code],
            department=ctx["whs"] if dept else None,
        )
        with pytest.raises(ValidationError) as caught:
            row.clean()
    found = {e.code for errors in caught.value.error_dict.values() for e in errors}
    assert rule in found


def test_net_pay_may_post_to_a_bank_account(ctx: dict[str, Any]) -> None:
    mapping(ctx, P.NET_PAY_CLEARING, "1010")
    with org_context(ctx["org"]):
        assert account_for(ctx["org"], P.NET_PAY_CLEARING).code == "1010"


def test_one_row_per_purpose_and_department(ctx: dict[str, Any]) -> None:
    mapping(ctx, P.GROSS_WAGES, "6300")
    mapping(ctx, P.GROSS_WAGES, "5030", ctx["whs"])
    with org_context(ctx["org"]):
        with pytest.raises(ValidationError):
            mapping(ctx, P.GROSS_WAGES, "5030")
        for dept in (None, ctx["whs"]):
            with pytest.raises(IntegrityError), transaction.atomic():
                PayrollGLMap(
                    organisation=ctx["org"],
                    purpose=P.GROSS_WAGES,
                    account=ctx["accounts"]["6300"],
                    department=dept,
                ).save()
        with pytest.raises(IntegrityError), transaction.atomic():
            PayrollGLMap(
                organisation=ctx["org"],
                purpose=P.CPP_PAYABLE,
                account=ctx["accounts"]["2210"],
                department=ctx["whs"],
            ).save()


def test_audited_and_row_level_security(ctx: dict[str, Any]) -> None:
    row = mapping(ctx, P.GROSS_WAGES, "6300")
    with org_context(ctx["org"]):
        row.account = ctx["accounts"]["5030"]
        row.save()
        actions = list(
            AuditEvent.objects.filter(object_id=str(row.public_id))
            .order_by("id")
            .values_list("action", flat=True)
        )
    assert actions == ["payroll.payrollglmap.created", "payroll.payrollglmap.updated"]
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relforcerowsecurity FROM pg_class WHERE relname = 'payroll_payrollglmap'"
        )
        assert cursor.fetchone() == (True,)
