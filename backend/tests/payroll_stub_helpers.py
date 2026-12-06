"""Shared helpers of the stub and register tests (N-05)."""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from django.db import transaction

from numo9.payroll.models import PayItemKind, PayRun, PayRunItem, PayRunLine, PayRunType
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

E, B, S, D, R, ER = (
    PayItemKind.EARNING,
    PayItemKind.BENEFIT,
    PayItemKind.STATUTORY,
    PayItemKind.DEDUCTION,
    PayItemKind.REIMBURSEMENT,
    PayItemKind.EMPLOYER,
)

#: Maya's stub of the N-05 frames: 2,615.38 salary (75 h), group term life 18.40, CPP 147.61,
#: EI 42.63, federal 254.17, Ontario 128.40, RRSP 150.00 → net 1,892.57; employer CPP 147.61 +
#: EI 59.68 + group life premium 18.40.
MAYA: list[tuple[str, str, str]] = [
    (E, "salary", "2615.38"),
    (B, "group_term_life", "18.40"),
    (S, "cpp", "147.61"),
    (S, "ei", "42.63"),
    (S, "federal_tax", "254.17"),
    (S, "provincial_tax", "128.40"),
    (D, "rrsp", "150.00"),
    (ER, "cpp_employer", "147.61"),
    (ER, "ei_employer", "59.68"),
]


def add_line(
    pay_run: PayRun,
    worker: Any,
    items: Sequence[tuple[str, str, str]],
    *,
    hours: str | None = None,
    **fields: Any,
) -> PayRunLine:
    """A line whose items are typed (``manual``: calculation keeps them); figures saved."""
    with org_context(pay_run.organisation):
        row = PayRunLine(
            organisation=pay_run.organisation,
            run=pay_run,
            worker=worker,
            province=fields.pop("province", "ON"),
            **fields,
        )
        if hours is not None:
            row.hours = Decimal(hours)
        row.save()
        for sort, (kind, code, amount) in enumerate(items):
            quantity = Decimal(hours) if (hours is not None and code == "salary") else None
            PayRunItem(
                organisation=pay_run.organisation,
                line=row,
                kind=kind,
                code=code,
                amount=Decimal(amount),
                quantity=quantity,
                sort=sort,
                manual=True,
            ).save()
        row.recompute()
        row.save()
        pay_run.recompute_totals()
        pay_run.save()
        return row


def new_run(org: Organisation, pay_date: dt.date, run_type: str = PayRunType.BONUS) -> PayRun:
    """An off-cycle draft run paid on ``pay_date`` (no population: only typed items)."""
    with org_context(org), transaction.atomic():
        row = PayRun(
            organisation=org,
            run_type=run_type,
            period_start=pay_date,
            period_end=pay_date,
            pay_date=pay_date,
        )
        row.full_clean()
        row.save()
        return row


def approve_run(pay_run: PayRun, team: dict[str, Any]) -> PayRun:
    from numo9.payroll.approvals import approve, submit_for_approval
    from numo9.payroll.runs import calculate

    pay_run = calculate(pay_run, team["dana"])
    pay_run = submit_for_approval(pay_run, team["dana"])
    return approve(pay_run, team["omar"])


def posted(pay_run: PayRun, team: dict[str, Any]) -> PayRun:
    """Calculate (Dana), submit (Dana), approve (Omar) and post (Dana) the run."""
    from numo9.payroll.posting import post

    return post(approve_run(pay_run, team), team["dana"]).run


def posted_run(
    org: Organisation,
    team: dict[str, Any],
    lines: Sequence[tuple[Any, Sequence[tuple[str, str, str]]]],
    pay_date: dt.date,
    **fields: Any,
) -> PayRun:
    pay_run = new_run(org, pay_date, **fields)
    for worker, items in lines:
        add_line(pay_run, worker, items)
    return posted(pay_run, team)


def stub_org(name: str = "Maple & Pine Supply Co.") -> Organisation:
    """``chart_org`` (Ontario chart, wages → 6300) plus 2290 Other deductions payable mapped for
    the employees' other deductions (RRSP, union dues)."""
    from numo9.ledger.models import Account
    from numo9.payroll.models import GLPurpose, PayrollGLMap
    from tests.payroll_run_helpers import chart_org

    org = chart_org(name)
    with org_context(org):
        account = Account(
            organisation=org,
            code="2290",
            name_i18n={"en-ca": "Other deductions payable"},
            type="liability",
            subtype="current_liability",
        )
        account.save()
        PayrollGLMap(organisation=org, purpose=GLPurpose.DEDUCTIONS_PAYABLE, account=account).save()
    return org
