"""Payroll GL mapping (N-02-T09): which account each payroll journal line posts to.

``account_for(organisation, purpose, department=None)`` resolves, in order:

1. the ``PayrollGLMap`` row for the purpose and the department (expense purposes only);
2. the purpose's row without a department;
3. the chart's **system account** for the purpose (``ledger.SystemRole``): CPP / QPP / EI / QPIP
   payable, income tax withheld, vacation pay payable, workers' compensation payable, employer
   health tax payable, and wages payable for the net pay clearing account — the accounts the
   Canadian chart template (C-01) creates;
4. employer contributions only: the gross wages expense account of the department;

otherwise ``GLMappingMissing`` (``payroll.glmap.missing``): "No account is mapped for “Gross wages
expense” (Warehouse). Map it in Payroll settings › GL mapping." — the posting (N-02-T10) and the
pre-flight checks (N-02-T06) refuse with it, naming the purpose and the department.

``targets(item)`` says what an item posts (``PayRunItem.code`` → purposes):

==================  =======================================  ======================================
kind                debit                                     credit
==================  =======================================  ======================================
earning             gross wages expense (department)          —
statutory           —                                         its liability (``STATUTORY_CODES``)
deduction           —                                         other deductions payable
employer            employer contributions expense (dept.)    its liability (``EMPLOYER_CODES``)
benefit             not posted: a non-cash taxable benefit is income for tax (T4), its cost is
                    already in the books where it was paid
reimbursement       its item type's account, else gross       —  (paid with the net pay, N-03)
                    wages expense (department)
==================  =======================================  ======================================

An item's own ``account`` (an N-03 item type's) replaces the earning / deduction account, and
the liability of an employer contribution. An unknown statutory or employer code with no account
is refused (``payroll.glmap.unknown_code``). Net pay is credited to the net pay clearing account.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from django.utils.translation import gettext as _

from numo9.ledger.models import Account, AccountStatus, SystemRole

from .models import GLPurpose, PayItemKind, PayrollGLMap, PayRun, PayRunItem
from .runs import PayRunRefused

P = GLPurpose

#: Purposes with a system account in the chart.
SYSTEM_ROLES: dict[str, str] = {
    P.CPP_PAYABLE: SystemRole.CPP_PAYABLE,
    P.QPP_PAYABLE: SystemRole.QPP_PAYABLE,
    P.EI_PAYABLE: SystemRole.EI_PAYABLE,
    P.QPIP_PAYABLE: SystemRole.QPIP_PAYABLE,
    P.INCOME_TAX_PAYABLE: SystemRole.INCOME_TAX_WITHHELD,
    P.VACATION_PAYABLE: SystemRole.VACATION_PAYABLE,
    P.WORKERS_COMP_PAYABLE: SystemRole.WORKERS_COMP_PAYABLE,
    P.EHT_PAYABLE: SystemRole.EHT_PAYABLE,
    P.NET_PAY_CLEARING: SystemRole.WAGES_PAYABLE,
}

#: Employee statutory deduction codes → the liability they are owed to.
STATUTORY_CODES: dict[str, str] = {
    "cpp": P.CPP_PAYABLE,
    "cpp2": P.CPP_PAYABLE,
    "qpp": P.QPP_PAYABLE,
    "qpp2": P.QPP_PAYABLE,
    "ei": P.EI_PAYABLE,
    "qpip": P.QPIP_PAYABLE,
    "income_tax": P.INCOME_TAX_PAYABLE,
    "federal_tax": P.INCOME_TAX_PAYABLE,
    "provincial_tax": P.INCOME_TAX_PAYABLE,
    "quebec_tax": P.QUEBEC_TAX_PAYABLE,
}

#: Employer contribution codes → the liability they are owed to.
EMPLOYER_CODES: dict[str, str] = {
    "cpp_employer": P.CPP_PAYABLE,
    "cpp2_employer": P.CPP_PAYABLE,
    "qpp_employer": P.QPP_PAYABLE,
    "qpp2_employer": P.QPP_PAYABLE,
    "ei_employer": P.EI_PAYABLE,
    "qpip_employer": P.QPIP_PAYABLE,
    "eht": P.EHT_PAYABLE,
    # N-07-T06: Québec Health Services Fund (an employer contribution type of code "hsf").
    "hsf": P.EHT_PAYABLE,
    "workers_comp": P.WORKERS_COMP_PAYABLE,
    "vacation_accrual": P.VACATION_PAYABLE,
    # N-03: the employer's group RRSP contribution is owed to the plan carrier.
    "rrsp_match": P.DEDUCTIONS_PAYABLE,
}


class GLMappingMissing(PayRunRefused):
    """No account for a purpose (or an item code nobody maps)."""


@dataclass(frozen=True)
class Target:
    """What one item posts: the purposes (or explicit accounts) of its debit and credit."""

    debit: str | None = None
    credit: str | None = None
    debit_account: Account | None = None
    credit_account: Account | None = None


def _purpose_label(purpose: str) -> str:
    return str(GLPurpose(purpose).label)


def _system_account(organisation: Any, purpose: str) -> Account | None:
    role = SYSTEM_ROLES.get(purpose)
    if role is None:
        return None
    found: Account | None = Account.objects.filter(
        organisation=organisation, system_role=role, status=AccountStatus.ACTIVE
    ).first()
    return found


def _mapped(organisation: Any, purpose: str, department: Any) -> Account | None:
    rows = PayrollGLMap.objects.filter(
        organisation=organisation, purpose=purpose, deleted_at__isnull=True
    ).select_related("account")
    row: PayrollGLMap | None = None
    if department is not None:
        row = rows.filter(department=department).first()
    if row is None:
        row = rows.filter(department__isnull=True).first()
    account: Account | None = row.account if row is not None else None
    return account


def find_account(organisation: Any, purpose: str, department: Any = None) -> Account | None:
    """The account for ``purpose`` (module docstring, steps 1–4), or None."""
    found = _mapped(organisation, purpose, department) or _system_account(organisation, purpose)
    if found is None and purpose == P.EMPLOYER_CONTRIBUTIONS:
        found = find_account(organisation, P.GROSS_WAGES, department)
    return found


def missing(purpose: str, department: Any = None) -> GLMappingMissing:
    if department is not None:
        return GLMappingMissing(
            _(
                "No account is mapped for “%(purpose)s” (%(department)s). Map it in Payroll "
                "settings › GL mapping."
            ),
            code="payroll.glmap.missing",
            params={"purpose": _purpose_label(purpose), "department": department.name},
        )
    return GLMappingMissing(
        _("No account is mapped for “%(purpose)s”. Map it in Payroll settings › GL mapping."),
        code="payroll.glmap.missing",
        params={"purpose": _purpose_label(purpose)},
    )


def account_for(organisation: Any, purpose: str, department: Any = None) -> Account:
    found = find_account(organisation, purpose, department)
    if found is None:
        raise missing(purpose, department)
    return found


def _unknown(item: PayRunItem) -> GLMappingMissing:
    return GLMappingMissing(
        _(
            "Payroll doesn't know where to post “%(code)s” (%(kind)s). Give the item an account "
            "or use a known code."
        ),
        code="payroll.glmap.unknown_code",
        params={"code": item.code, "kind": str(PayItemKind(item.kind).label).lower()},
    )


def targets(item: PayRunItem) -> Target:
    """What ``item`` posts (module docstring table)."""
    explicit = item.account if item.account_id else None
    if item.kind == PayItemKind.EARNING:
        return Target(debit=P.GROSS_WAGES, debit_account=explicit)
    if item.kind == PayItemKind.REIMBURSEMENT:  # N-03: its type's account, else gross wages
        return Target(debit=P.GROSS_WAGES, debit_account=explicit)
    if item.kind == PayItemKind.DEDUCTION:
        return Target(credit=P.DEDUCTIONS_PAYABLE, credit_account=explicit)
    if item.kind == PayItemKind.STATUTORY:
        if item.code in STATUTORY_CODES:
            return Target(credit=STATUTORY_CODES[item.code], credit_account=explicit)
        if explicit is not None:
            return Target(credit_account=explicit)
        raise _unknown(item)
    if item.kind == PayItemKind.EMPLOYER:
        liability = EMPLOYER_CODES.get(item.code)
        if liability is None and explicit is None:
            raise _unknown(item)
        return Target(debit=P.EMPLOYER_CONTRIBUTIONS, credit=liability, credit_account=explicit)
    return Target()  # taxable benefit: not posted


def required(run: PayRun) -> list[tuple[str, Any]]:
    """Every (purpose, department) the run's posting needs, in a stable order."""
    needed: dict[tuple[str, int | None], tuple[str, Any]] = {}

    def need(purpose: str | None, account: Account | None, department: Any) -> None:
        if purpose is None or account is not None:
            return
        dept = department if purpose in (P.GROSS_WAGES, P.EMPLOYER_CONTRIBUTIONS) else None
        needed.setdefault((purpose, getattr(dept, "pk", None)), (purpose, dept))

    for line in run.lines.select_related("department").prefetch_related("items__account"):
        for item in line.items.all():
            target = targets(item)
            need(target.debit, target.debit_account, line.department)
            need(target.credit, target.credit_account, line.department)
        need(P.NET_PAY_CLEARING, None, None)
    return list(needed.values())


def problems(run: PayRun) -> list[GLMappingMissing]:
    """Every missing mapping of the run (empty = it can post) — for the pre-flight list."""
    found: list[GLMappingMissing] = []
    try:
        needs: Iterable[tuple[str, Any]] = required(run)
    except GLMappingMissing as error:
        return [error]
    reported: set[tuple[str, Any]] = set()
    for purpose, department in needs:
        dept = getattr(department, "pk", None)
        if purpose == P.EMPLOYER_CONTRIBUTIONS and (P.GROSS_WAGES, dept) in reported:
            continue  # it falls back to gross wages: one message is enough
        if find_account(run.organisation, purpose, department) is None:
            found.append(missing(purpose, department))
            reported.add((purpose, dept))
    return found


def assert_mapped(run: PayRun) -> None:
    """Refuse with the first missing mapping (the posting's check)."""
    found = problems(run)
    if found:
        raise found[0]
