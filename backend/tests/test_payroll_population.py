"""N-02-T07 — run population: active employees on the schedule, salaried amounts pro-rated by
calendar days for joiners and leavers.

Acceptance: a joiner mid-period is paid pro rata. Also: full-period salary and hourly pay, a
leaver, who is left out (terminated before the period, contractor, draft, another schedule, pay
starting later), rate change mid-period, rehire inside the period, province and department
snapshots, re-population (manual items kept, new workers added, a calculated run made stale),
add_worker rules, WorkerPay validation / overlap / audit.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from numo9.audit.models import AuditEvent
from numo9.payroll.models import PayBasis, PayItemKind, PayRunLine, PayRunType, WorkerPay
from numo9.payroll.population import add_worker, create_regular_run, populate
from numo9.payroll.runs import PayRunRefused, add_item, calculate
from numo9.people.assignments import assign
from numo9.people.lifecycle import rehire, terminate
from numo9.people.provinces import change_province
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_run_helpers import PAY_DATE, PERIOD, employee, run, schedule, worker_pay
from tests.people_helpers import department, position, worker

pytestmark = pytest.mark.django_db
D = dt.date


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    return {"org": org, "schedule": schedule(org)}


def new_run(ctx: dict[str, Any]) -> Any:
    return create_regular_run(ctx["schedule"], *PERIOD)


def lines(pay_run: Any) -> dict[str, PayRunLine]:
    with org_context(pay_run.organisation):
        return {
            str(row.worker): row for row in PayRunLine.objects.filter(run=pay_run).order_by("id")
        }


def regular_item(row: PayRunLine) -> Any:
    with org_context(row.organisation):
        return row.items.get(kind=PayItemKind.EARNING, manual=False)


def test_joiner_mid_period_is_paid_pro_rata(ctx: dict[str, Any]) -> None:
    employee(ctx["org"], ctx["schedule"], "Maya", "Chen")
    employee(
        ctx["org"],
        ctx["schedule"],
        "Gigi",
        "Okafor",
        hire_date=D(2026, 11, 27),
        annual_salary=Decimal("61000.00"),
    )
    pay_run = new_run(ctx)
    assert pay_run.pay_date == PAY_DATE  # Dec 5 + 6 days
    found = lines(pay_run)
    gigi = found["Gigi Okafor"]
    assert (gigi.days_paid, gigi.days_in_period) == (9, 14)
    item = regular_item(gigi)
    assert (item.code, item.rate, item.quantity) == ("salary", Decimal("2346.15"), Decimal("9"))
    assert gigi.gross == item.amount == Decimal("1508.24")  # 61,000 / 26 × 9 / 14
    assert found["Maya Chen"].gross == Decimal("2615.38")  # 68,000 / 26, full period
    pay_run.refresh_from_db()
    assert pay_run.gross == Decimal("4123.62")


def test_leaver_is_paid_to_the_termination_day(ctx: dict[str, Any]) -> None:
    ryan = employee(
        ctx["org"], ctx["schedule"], "Ryan", "OConnor", annual_salary=Decimal("52000.00")
    )
    with org_context(ctx["org"]):
        terminate(ryan, D(2026, 12, 1), "Resigned")
    row = lines(new_run(ctx))["Ryan OConnor"]
    assert row.days_paid == 10  # Nov 22 … Dec 1
    assert row.gross == Decimal("1428.57")  # 2,000.00 × 10 / 14


def test_hourly_full_and_partial_periods(ctx: dict[str, Any]) -> None:
    hourly = {
        "pay_basis": PayBasis.HOURLY,
        "hourly_rate": Decimal("24.50"),
        "hours_per_period": Decimal("80"),
    }
    employee(ctx["org"], ctx["schedule"], "Priya", "Nair", **hourly)
    employee(ctx["org"], ctx["schedule"], "Leo", "Roy", hire_date=D(2026, 11, 29), **hourly)
    found = lines(new_run(ctx))
    priya, leo = found["Priya Nair"], found["Leo Roy"]
    assert (priya.hours, priya.gross, priya.pay_basis) == (
        Decimal("80.00"),
        Decimal("1960.00"),
        "hourly",
    )
    assert leo.days_paid == 7 and leo.hours == Decimal("40.00")
    assert leo.gross == Decimal("980.00")


def test_who_is_left_out(ctx: dict[str, Any]) -> None:
    org, sched = ctx["org"], ctx["schedule"]
    employee(org, sched, "Maya", "Chen")
    employee(org, sched, "Gone", "Before", status="terminated", termination_date=D(2026, 11, 20))
    employee(org, sched, "Draft", "Hire", status="draft")
    employee(org, sched, "Future", "Hire", hire_date=D(2026, 12, 7))
    contractor = employee(org, sched, "Cam", "Contractor", type="contractor")
    other = schedule(org, name="Monthly", frequency="monthly", anchor_date=D(2026, 1, 1))
    employee(org, other, "Mo", "Monthly")
    late_pay = worker(org, legal_first_name="Late", legal_last_name="Pay", status="active")
    worker_pay(org, late_pay, sched, effective_from=D(2026, 12, 6))
    assert list(lines(new_run(ctx))) == ["Maya Chen"]
    assert contractor.type == "contractor"


def test_rate_in_force_on_the_last_day_employed(ctx: dict[str, Any]) -> None:
    maya = employee(ctx["org"], ctx["schedule"], "Maya", "Chen")
    with org_context(ctx["org"]):
        WorkerPay.objects.filter(worker=maya).update(effective_to=D(2026, 11, 30))
    worker_pay(
        ctx["org"],
        maya,
        ctx["schedule"],
        annual_salary=Decimal("72800.00"),
        effective_from=D(2026, 12, 1),
    )
    assert lines(new_run(ctx))["Maya Chen"].gross == Decimal("2800.00")


def test_rehire_inside_the_period_counts_both_stretches(ctx: dict[str, Any]) -> None:
    maya = employee(ctx["org"], ctx["schedule"], "Maya", "Chen")
    with org_context(ctx["org"]):
        terminate(maya, D(2026, 11, 25))
        rehire(maya, D(2026, 12, 1))
    row = lines(new_run(ctx))["Maya Chen"]
    assert row.days_paid == 4 + 5  # Nov 22–25 and Dec 1–5


def test_snapshots_province_on_pay_date_and_department(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    julien = employee(org, ctx["schedule"], "Julien", "Tremblay")
    whs = department(org, "WHS", "Warehouse")
    picker = position(org, "Picker", whs)
    with org_context(org):
        assign(julien, picker, None, D(2026, 1, 5))
        change_province(julien, "QC", D(2026, 11, 30))
    row = lines(new_run(ctx))["Julien Tremblay"]
    assert row.province == "QC" and row.department == whs
    assert row.tracking == {"department": "WHS"}


def test_repopulation_keeps_manual_items_and_adds_workers(ctx: dict[str, Any]) -> None:
    org, sched = ctx["org"], ctx["schedule"]
    employee(org, sched, "Maya", "Chen")
    pay_run = new_run(ctx)
    maya_line = lines(pay_run)["Maya Chen"]
    add_item(maya_line, kind=PayItemKind.EARNING, code="bonus", amount=Decimal("250.00"))
    pay_run = calculate(pay_run)
    employee(org, sched, "Omar", "Haddad", annual_salary=Decimal("92500.00"))
    pay_run = populate(pay_run)
    assert pay_run.stale  # a calculated run changed
    found = lines(pay_run)
    assert set(found) == {"Maya Chen", "Omar Haddad"}
    assert found["Maya Chen"].gross == Decimal("2865.38")  # salary kept once + bonus kept
    with org_context(org):
        assert found["Maya Chen"].items.count() == 2


def test_add_worker_rules(ctx: dict[str, Any]) -> None:
    org, sched = ctx["org"], ctx["schedule"]
    maya = employee(org, sched, "Maya", "Chen")
    pay_run = new_run(ctx)
    contractor = employee(org, sched, "Cam", "Contractor", type="contractor")
    gone = employee(
        org, sched, "Gone", "Before", status="terminated", termination_date=D(2026, 11, 20)
    )
    for person, rule in (
        (contractor, "payroll.run.contractor"),
        (gone, "payroll.run.not_employed"),
        (maya, "payroll.run.duplicate_worker"),
    ):
        with pytest.raises(PayRunRefused) as caught:
            add_worker(pay_run, person)
        assert caught.value.code == rule
    # a termination run may pay someone after their termination date (final pay by hand)
    final = run(org, None, run_type=PayRunType.TERMINATION)
    row = add_worker(final, gone)
    assert row.gross == Decimal("0.00")  # no generated regular pay in an off-cycle run


def test_worker_pay_validation_overlap_and_audit(ctx: dict[str, Any]) -> None:
    org, sched = ctx["org"], ctx["schedule"]
    maya = employee(org, sched, "Maya", "Chen")
    with org_context(org):
        hourly_without_rate = WorkerPay(
            organisation=org,
            worker=maya,
            schedule=sched,
            pay_basis=PayBasis.HOURLY,
            effective_from=D(2027, 1, 1),
        )
        with pytest.raises(ValidationError):
            hourly_without_rate.full_clean()
        with pytest.raises(IntegrityError), transaction.atomic():
            WorkerPay(
                organisation=org,
                worker=maya,
                schedule=sched,
                annual_salary=Decimal("1"),
                effective_from=D(2026, 6, 1),
            ).save()
        setup = WorkerPay.objects.get(worker=maya)
        setup.annual_salary = Decimal("70000.00")
        setup.save()
        changes = (
            AuditEvent.objects.filter(object_id=str(setup.public_id))
            .order_by("-id")
            .values_list("changes", flat=True)
            .first()
        )
    assert changes is not None
    assert changes["annual_salary"] == ["68000.00", "70000.00"]  # gap-37: old → new
