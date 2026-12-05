"""Shared helpers of the pay-run tests (N-02)."""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from django.db import transaction

from numo9.payroll.models import (
    PayFrequency,
    PayItemKind,
    PayRun,
    PayRunItem,
    PayRunLine,
    PaySchedule,
)
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

#: Bi-weekly period 25 of 2026 (Sunday Nov 22 – Saturday Dec 5), paid Friday Dec 11.
PERIOD = (dt.date(2026, 11, 22), dt.date(2026, 12, 5))
PAY_DATE = dt.date(2026, 12, 11)


def schedule(org: Organisation, **fields: Any) -> PaySchedule:
    values: dict[str, Any] = {
        "name": "Bi-weekly staff",
        "frequency": PayFrequency.BIWEEKLY,
        "anchor_date": dt.date(2026, 1, 4),
        "pay_date_offset_days": 6,
        **fields,
    }
    with org_context(org):
        row = PaySchedule(organisation=org, **values)
        row.full_clean()
        row.save()
        return row


def run(org: Organisation, sched: PaySchedule | None = None, **fields: Any) -> PayRun:
    values: dict[str, Any] = {
        "schedule": sched,
        "period_start": PERIOD[0],
        "period_end": PERIOD[1],
        "pay_date": PAY_DATE,
        **fields,
    }
    with org_context(org), transaction.atomic():
        row = PayRun(organisation=org, **values)
        row.full_clean()
        row.save()
        return row


def line(
    pay_run: PayRun, worker: Any, items: Sequence[tuple[str, str, str]] = (), **fields: Any
) -> PayRunLine:
    """A line with items ``(kind, code, amount)``; figures recomputed and saved."""
    with org_context(pay_run.organisation):
        row = PayRunLine(organisation=pay_run.organisation, run=pay_run, worker=worker, **fields)
        row.save()
        for sort, (kind, code, amount) in enumerate(items):
            PayRunItem(
                organisation=pay_run.organisation,
                line=row,
                kind=kind,
                code=code,
                amount=Decimal(amount),
                sort=sort,
            ).save()
        row.recompute()
        row.save()
        pay_run.recompute_totals()
        pay_run.save()
        return row


#: A simple calculated line: 2,615.38 salary, CPP 143.27, EI 42.63, tax 382.10, employer CPP
#: 143.27 and EI 59.68 → net 2,047.38, employer cost 202.95.
MAYA_ITEMS: list[tuple[str, str, str]] = [
    (PayItemKind.EARNING, "salary", "2615.38"),
    (PayItemKind.STATUTORY, "cpp", "143.27"),
    (PayItemKind.STATUTORY, "ei", "42.63"),
    (PayItemKind.STATUTORY, "income_tax", "382.10"),
    (PayItemKind.EMPLOYER, "cpp_employer", "143.27"),
    (PayItemKind.EMPLOYER, "ei_employer", "59.68"),
]


def worker_pay(org: Organisation, worker: Any, sched: PaySchedule, **fields: Any) -> Any:
    """A saved ``WorkerPay`` (salary 68,000.00 from the hire date by default)."""
    from numo9.payroll.models import PayBasis, WorkerPay

    values: dict[str, Any] = {
        "pay_basis": PayBasis.SALARY,
        "annual_salary": Decimal("68000.00"),
        "effective_from": worker.hire_date,
        **fields,
    }
    if values["pay_basis"] == PayBasis.HOURLY:
        values.pop("annual_salary", None)
    with org_context(org):
        row = WorkerPay(organisation=org, worker=worker, schedule=sched, **values)
        row.full_clean()
        row.save()
        return row


def employee(org: Organisation, sched: PaySchedule, first: str, last: str, **fields: Any) -> Any:
    """An active Ontario employee on ``sched`` (pay fields: ``salary``, ``hourly_rate``…)."""
    from tests.people_helpers import worker

    pay_fields = {
        k: fields.pop(k)
        for k in ("annual_salary", "hourly_rate", "hours_per_period", "pay_basis")
        if k in fields
    }
    person = worker(
        org,
        legal_first_name=first,
        legal_last_name=last,
        email=f"{first.lower()}.{last.lower()}@mapleandpine.ca",
        status=fields.pop("status", "active"),
        **fields,
    )
    worker_pay(org, person, sched, **pay_fields)
    return person


def payroll_team(org: Organisation) -> dict[str, Any]:
    """Dana Lee (Payroll, prepares runs, limit 30,000), Omar Haddad (Owner, limit 50,000), Sam
    Patel (Admin, limit 20,000) and Noor Ali (Admin, no pay-run limit)."""
    from numo9.accounts.models import User
    from numo9.rbac.models import ApprovalLimit
    from numo9.tenancy.models import OrganisationMember

    team: dict[str, Any] = {}
    for key, name, role, limit in (
        ("dana", "Dana Lee", "payroll", "30000"),
        ("omar", "Omar Haddad", "owner", "50000"),
        ("sam", "Sam Patel", "admin", "20000"),
        ("noor", "Noor Ali", "admin", None),
    ):
        user = User.objects.create_user(f"{key}@mapleandpine.ca", name=name)
        OrganisationMember.objects.create(organisation=org, user=user, role=role)
        if limit is not None:
            with org_context(org):
                ApprovalLimit.objects.create(
                    organisation=org, user=user, doc_type="pay_run", max_amount=Decimal(limit)
                )
        team[key] = user
    return team


def priced_run(org: Organisation, gross: str, employer: str = "0.00", **fields: Any) -> PayRun:
    """A draft run with one line: ``gross`` salary and ``employer`` employer CPP."""
    from tests.people_helpers import worker

    sched = fields.pop("sched", None)
    if sched is None and fields.get("run_type", "regular") == "regular":
        with org_context(org):
            sched = PaySchedule.objects.filter(name="Bi-weekly staff").first()
        if sched is None:
            sched = schedule(org)
        if "period_start" not in fields:  # one regular run per period: use the next free one
            with org_context(org):
                taken = PayRun.objects.filter(schedule=sched, run_type="regular").count()
            fields["period_start"] = PERIOD[0] - dt.timedelta(days=14 * taken)
            fields["period_end"] = PERIOD[1] - dt.timedelta(days=14 * taken)
    pay_run = run(org, sched, **fields)
    items = [(PayItemKind.EARNING, "salary", gross)]
    if Decimal(employer):
        items.append((PayItemKind.EMPLOYER, "cpp_employer", employer))
        items.append((PayItemKind.STATUTORY, "cpp", employer))
    line(pay_run, worker(org, status="active"), items)
    pay_run.refresh_from_db()
    return pay_run


#: Statutory items added to each line of ``approved_run`` (synthetic amounts — N-04 computes
#: the real ones): (kind, code, amount).
STATUTORY_ITEMS: list[tuple[str, str, str]] = [
    (PayItemKind.STATUTORY, "cpp", "143.27"),
    (PayItemKind.STATUTORY, "ei", "42.63"),
    (PayItemKind.STATUTORY, "income_tax", "382.10"),
    (PayItemKind.EMPLOYER, "cpp_employer", "143.27"),
    (PayItemKind.EMPLOYER, "ei_employer", "59.68"),
]


def chart_org(name: str = "Maple & Pine Supply Co.") -> Organisation:
    """An organisation with the Ontario chart and gross wages mapped to 6300 Salaries and
    wages."""
    from numo9.ledger.models import Account
    from numo9.ledger.template import load_template
    from numo9.payroll.models import GLPurpose, PayrollGLMap

    org = Organisation.objects.create(name=name)
    load_template(org, "ON")
    with org_context(org):
        PayrollGLMap(
            organisation=org,
            purpose=GLPurpose.GROSS_WAGES,
            account=Account.objects.get(code="6300"),
        ).save()
    return org


def approved_run(org: Organisation, team: dict[str, Any], **fields: Any) -> PayRun:
    """A regular run for Maya Chen (68,000, Operations) and Omar Haddad (92,500), each with the
    synthetic statutory items, calculated and submitted by Dana and approved by Omar."""
    from numo9.payroll.approvals import approve, submit_for_approval
    from numo9.payroll.population import create_regular_run
    from numo9.payroll.runs import add_item, calculate
    from numo9.people.assignments import assign
    from tests.people_helpers import department, position

    sched = schedule(org)
    maya = employee(org, sched, "Maya", "Chen")
    employee(org, sched, "Omar", "Haddad", annual_salary=Decimal("92500.00"))
    ops = department(org, "OPS", "Operations")
    clerk = position(org, "Clerk", ops)
    with org_context(org):
        assign(maya, clerk, None, dt.date(2026, 1, 5))
    pay_run = create_regular_run(sched, *PERIOD, user=team["dana"], **fields)
    with org_context(org):
        for row in pay_run.lines.all():
            for kind, code, amount in STATUTORY_ITEMS:
                add_item(row, kind=kind, code=code, amount=Decimal(amount), manual=False)
    pay_run = calculate(pay_run, team["dana"])
    pay_run = submit_for_approval(pay_run, team["dana"])
    return approve(pay_run, team["omar"])
