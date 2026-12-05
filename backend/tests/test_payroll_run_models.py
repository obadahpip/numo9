"""N-02-T04 — ``PayRun`` + ``PayRunLine`` (per worker) + ``PayRunItem`` (earning, deduction,
taxable benefit, statutory deduction, employer contribution).

Acceptance: migration (payroll 0005 applies; the models work). Also: run numbers per pay-date
year, line and run totals, approval amount, one regular run per schedule and period (voided runs
make room, off-cycle runs never conflict), reversal link, a posted run has its journal, worker
PROTECT, audit of the run, organisation scoping and row-level security on the three tables.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError

from numo9.audit.models import AuditEvent
from numo9.payroll.models import (
    PayItemKind,
    PayRun,
    PayRunError,
    PayRunItem,
    PayRunLine,
    PayRunStatus,
    PayRunType,
)
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_run_helpers import MAYA_ITEMS, PAY_DATE, line, run, schedule
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def test_migration_applied_and_tables_have_row_level_security() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relname, relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname IN "
            "('payroll_payrun', 'payroll_payrunline', 'payroll_payrunitem') ORDER BY relname"
        )
        assert cursor.fetchall() == [
            ("payroll_payrun", True, True),
            ("payroll_payrunitem", True, True),
            ("payroll_payrunline", True, True),
        ]


def test_numbers_follow_the_pay_date_year(org: Organisation) -> None:
    sched = schedule(org)
    first = run(org, sched)
    second = run(org, None, run_type=PayRunType.BONUS)
    january = run(
        org,
        sched,
        period_start=dt.date(2026, 12, 20),
        period_end=dt.date(2027, 1, 2),
        pay_date=dt.date(2027, 1, 8),
    )
    assert (first.number, second.number, january.number) == ("2026-01", "2026-02", "2027-01")
    assert str(first) == "Pay run 2026-01"
    assert first.status == PayRunStatus.DRAFT and not first.is_off_cycle and second.is_off_cycle


def test_lines_items_and_totals(org: Organisation) -> None:
    pay_run = run(org, schedule(org))
    maya = worker(org)
    omar = worker(org, legal_first_name="Omar", legal_last_name="Haddad", email="omar@mp.ca")
    first = line(pay_run, maya, MAYA_ITEMS, province="ON")
    line(
        pay_run,
        omar,
        [
            (PayItemKind.EARNING, "salary", "3557.69"),
            (PayItemKind.BENEFIT, "group_term_life", "12.40"),
            (PayItemKind.DEDUCTION, "union_dues", "25.00"),
            (PayItemKind.STATUTORY, "cpp", "199.33"),
            (PayItemKind.EMPLOYER, "cpp_employer", "199.33"),
        ],
    )
    assert (first.gross, first.employee_deductions, first.employer_contributions, first.net) == (
        Decimal("2615.38"),
        Decimal("568.00"),
        Decimal("202.95"),
        Decimal("2047.38"),
    )
    pay_run.refresh_from_db()
    assert pay_run.gross == Decimal("6173.07")
    assert pay_run.benefits == Decimal("12.40")  # non-cash: not in gross or net
    assert pay_run.employee_deductions == Decimal("792.33")
    assert pay_run.net == Decimal("5380.74")
    assert pay_run.approval_amount == Decimal("6173.07") + Decimal("402.28")


def test_one_regular_run_per_schedule_and_period(org: Organisation) -> None:
    sched = schedule(org)
    first = run(org, sched)
    with pytest.raises(ValidationError):  # full_clean checks the constraint
        run(org, sched)
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        PayRun(
            organisation=org,
            schedule=sched,
            period_start=first.period_start,
            period_end=first.period_end,
            pay_date=PAY_DATE,
        ).save()  # the database refuses it too
    # off-cycle runs for the same days never take the period
    run(org, sched, run_type=PayRunType.BONUS)
    run(org, sched, run_type=PayRunType.CORRECTION)
    # a voided run makes room for a new regular run
    with org_context(org):
        PayRun.objects.filter(pk=first.pk).update(status=PayRunStatus.VOIDED)
    assert run(org, sched).number == "2026-04"


def test_regular_run_needs_a_schedule_and_period_order(org: Organisation) -> None:
    with org_context(org):
        draft = PayRun(
            organisation=org,
            period_start=dt.date(2026, 12, 5),
            period_end=dt.date(2026, 11, 22),
            pay_date=PAY_DATE,
        )
        with pytest.raises(PayRunError) as caught:
            draft.clean()
    found = {e.code for errors in caught.value.error_dict.values() for e in errors}
    assert found == {"payroll.run.period", "payroll.run.schedule_required"}


def test_database_checks(org: Organisation) -> None:
    sched = schedule(org)
    pay_run = run(org, sched)
    with org_context(org):
        for values in (
            {"status": "lost"},
            {"run_type": "holiday"},
            {"tax_method": "guess"},
            {"status": PayRunStatus.POSTED},  # no journal
            {"run_type": PayRunType.REVERSAL},  # reverses nobody
            {"reverses": pay_run, "run_type": PayRunType.REGULAR},
        ):
            with pytest.raises(IntegrityError), transaction.atomic():
                PayRun.objects.filter(pk=pay_run.pk).update(**values)
        maya_line = line(pay_run, worker(org), MAYA_ITEMS, days_in_period=14, days_paid=9)
        with pytest.raises(IntegrityError), transaction.atomic():
            PayRunLine.objects.filter(pk=maya_line.pk).update(days_paid=15)
        with pytest.raises(IntegrityError), transaction.atomic():
            PayRunItem.objects.filter(line=maya_line).update(code="")
        with pytest.raises(IntegrityError), transaction.atomic():
            line(pay_run, maya_line.worker)  # one line per worker


def test_worker_with_lines_cannot_be_deleted(org: Organisation) -> None:
    maya = worker(org)
    line(run(org, schedule(org)), maya, MAYA_ITEMS)
    with org_context(org), pytest.raises(ProtectedError):
        maya.delete()


def test_run_is_audited_without_recalculated_figures(org: Organisation) -> None:
    pay_run = run(org, schedule(org))
    line(pay_run, worker(org), MAYA_ITEMS)
    with org_context(org):
        actions = list(
            AuditEvent.objects.filter(object_id=str(pay_run.public_id))
            .order_by("id")
            .values_list("action", flat=True)
        )
    assert actions == ["payroll.payrun.created"]  # totals saved by recompute add nothing


def test_scoped_to_the_organisation(org: Organisation) -> None:
    line(run(org, schedule(org)), worker(org), MAYA_ITEMS)
    other = Organisation.objects.create(name="Other Ltd.")
    with org_context(other):
        assert PayRun.objects.count() == PayRunLine.objects.count() == 0
        assert PayRunItem.objects.count() == 0
