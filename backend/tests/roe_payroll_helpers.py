"""Payroll history for the ROE auto-fill tests (N-09-T03, T04, T10): an employee activated and
terminated through the M-01 lifecycle, and pay runs written straight to the state they would
reach (posted with their journal, or calculated / approved / draft / voided), each line with the
items and the ``bases`` the N-03 / N-04 calculators store."""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from numo9.payroll.models import PayItemKind, PayRun, PayRunItem, PayRunLine, PaySchedule
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

D = dt.date
#: (code, amount) or (code, amount, quantity) or (code, amount, quantity, kind).
Item = tuple[Any, ...]


def payroll_org(name: str = "Maple & Pine Supply Co.") -> Organisation:
    """An organisation ready for ROEs (``roe_org``) with the Ontario chart and gross wages mapped
    to 6300 Salaries and wages (runs can be posted)."""
    from numo9.ledger.models import Account
    from numo9.ledger.template import load_template
    from numo9.payroll.models import GLPurpose, PayrollGLMap
    from tests.roe_helpers import roe_org

    org = roe_org(name)
    load_template(org, "ON")
    with org_context(org):
        PayrollGLMap(
            organisation=org,
            purpose=GLPurpose.GROSS_WAGES,
            account=Account.objects.get(code="6300"),
        ).save()
    return org


def journal(pay_run: PayRun) -> Any:
    """A real payroll journal for the run (posted runs must have one)."""
    from numo9.ledger.services import post_journal
    from numo9.orgsettings.models import LockModule
    from numo9.payroll.posting import CALLER, build_spec

    return post_journal(
        build_spec(pay_run),
        organisation=pay_run.organisation,
        module=LockModule.PAYROLL,
        caller=CALLER,
    )


def hire(org: Organisation, *, terminated: dt.date | None = None, **fields: Any) -> Any:
    """An activated employee (employment period from the hire date), terminated on
    ``terminated`` when given."""
    from numo9.people.lifecycle import activate, terminate
    from tests.roe_helpers import roe_worker

    person = roe_worker(org, **fields)
    with org_context(org):
        activate(person)
        if terminated is not None:
            terminate(person, terminated, "Laid off")
        person.refresh_from_db()
    return person


def pay(
    org: Organisation,
    person: Any,
    start: dt.date,
    end: dt.date,
    items: Sequence[Item],
    *,
    sched: PaySchedule | None = None,
    pay_date: dt.date | None = None,
    run_type: str = "regular",
    status: str = "posted",
    province: str = "ON",
    insurable: str | None = None,
    pay_basis: str = "salary",
    hours: str = "0",
    reverses: PayRun | None = None,
) -> PayRunLine:
    """A run with one line for ``person``. Earnings items are insurable unless ``insurable`` says
    otherwise; ``days_paid`` from the employment periods (salaried hours, proration)."""
    from numo9.payroll.population import proration

    pay_run = PayRun(
        organisation=org,
        schedule=sched if run_type == "regular" else None,
        run_type=run_type,
        period_start=start,
        period_end=end,
        pay_date=pay_date or end + dt.timedelta(days=6),
        reverses=reverses,
    )
    with org_context(org):
        pay_run.full_clean()
        pay_run.save()
        share = proration(person, start, end)
        days_in = (end - start).days + 1
        earnings = Decimal("0")
        line: PayRunLine = PayRunLine.objects.create(
            organisation=org,
            run=pay_run,
            worker=person,
            province=province,
            pay_basis=pay_basis,
            hours=Decimal(hours),
            days_in_period=days_in if run_type == "regular" else 0,
            days_paid=(share.days_paid if share else 0) if run_type == "regular" else 0,
        )
        for sort, item in enumerate(items):
            code, amount = item[0], Decimal(item[1])
            quantity = Decimal(item[2]) if len(item) > 2 and item[2] is not None else None
            kind = item[3] if len(item) > 3 else PayItemKind.EARNING
            if kind == PayItemKind.EARNING:
                earnings += amount
            PayRunItem.objects.create(
                organisation=org,
                line=line,
                kind=kind,
                code=code,
                amount=amount,
                quantity=quantity,
                sort=sort,
            )
        base = Decimal(insurable) if insurable is not None else earnings
        line.bases = {
            "province": province,
            "insurable": f"{base:.2f}",
            "pensionable": f"{earnings:.2f}",
            "qpip_insurable": f"{base:.2f}" if province == "QC" else "0.00",
            "taxable_federal": f"{earnings:.2f}",
            "taxable_provincial": f"{earnings:.2f}",
        }
        line.recompute()
        line.save()
        pay_run.recompute_totals()
        pay_run.save()
        moved: dict[str, Any] = {"status": status}
        if status in ("posted", "paid"):
            moved["journal"] = journal(pay_run)
        PayRun.objects.filter(pk=pay_run.pk).update(**moved)
        pay_run.refresh_from_db()
        line.refresh_from_db()
        return line


def regular_runs(
    org: Organisation,
    person: Any,
    sched: PaySchedule,
    first: dt.date,
    last: dt.date,
    full: Sequence[Item],
    *,
    skip: Sequence[dt.date] = (),
    partial: Any = None,
    **fields: Any,
) -> list[PayRunLine]:
    """Posted regular runs of ``sched`` for every pay period from the one containing ``first``
    to the one containing ``last``: ``full`` items, or ``partial(period, days_paid)`` for a
    prorated period; periods starting on a day of ``skip`` have no line (unpaid)."""
    from numo9.payroll.periods import periods_between
    from numo9.payroll.population import proration

    out: list[PayRunLine] = []
    for period in periods_between(sched, first, last, days_off=lambda day: False):
        if period.start in skip:
            continue
        with org_context(org):
            share = proration(person, period.start, period.end)
        if share is None:
            continue
        items = full if share.full or partial is None else partial(period, share.days_paid)
        out.append(pay(org, person, period.start, period.end, items, sched=sched, **fields))
    return out
