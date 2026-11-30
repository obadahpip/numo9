"""FN-02-T03 — loan schedule versions and lines, the line table partitioned by organisation.

Acceptance: the migration applies (and rolls back and forward). ``finance_loanscheduleline`` is
``PARTITION BY HASH (organisation_id)`` with 16 partitions like the journal lines, an
organisation's lines land in its hash partition, RLS holds on a partition addressed directly;
one active version per loan and version numbers unique per loan; every new version is audited
with its reason; posted lines can't be changed or deleted — by the model or by raw SQL on the
parent or a partition — while scheduled → posted stays allowed.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

import pytest
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor

from numo9.audit.models import AuditEvent
from numo9.finance import partitions
from numo9.finance.disbursement import disburse
from numo9.finance.models import (
    Loan,
    LoanScheduleLine,
    LoanScheduleVersion,
    ScheduleLineLocked,
    ScheduleLineStatus,
)
from numo9.finance.schedule import LoanTerms, Schedule, blended_schedule
from numo9.finance.versions import create_version
from numo9.partitioning import children, is_partitioned
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.finance_helpers import car_loan, chart_org

pytestmark = pytest.mark.django_db

D = Decimal
TABLE = "finance_loanscheduleline"


def _schedule(loan: Loan) -> Schedule:
    assert loan.term_months is not None and loan.first_payment_date is not None
    return blended_schedule(
        LoanTerms(
            principal=loan.principal,
            nominal_rate=loan.annual_rate_fraction,
            payments=loan.term_months,
            first_payment_date=loan.first_payment_date,
        )
    )


def _homes(org: Organisation) -> set[str]:
    with connection.cursor() as cursor:
        cursor.execute(
            f"SELECT DISTINCT tableoid::regclass::text FROM {TABLE} WHERE organisation_id = %s",  # noqa: S608
            [org.pk],
        )
        return {row[0] for row in cursor.fetchall()}


def _hash_home(org: Organisation) -> str:
    with connection.cursor() as cursor:
        for remainder in range(partitions.PARTITIONS):
            cursor.execute(
                f"SELECT satisfies_hash_partition('{TABLE}'::regclass, %s, %s, %s::bigint)",
                [partitions.PARTITIONS, remainder, org.pk],
            )
            if cursor.fetchone()[0]:
                return partitions.partition_name(remainder)
    raise AssertionError("no partition")


def _posted_line(org: Organisation) -> LoanScheduleLine:
    """Version 1 of a disbursed car loan with payment 1 posted to the disbursement journal."""
    loan = disburse(car_loan(org))
    create_version(loan, _schedule(loan), "First schedule")
    with org_context(org):
        line: LoanScheduleLine = LoanScheduleLine.objects.get(version__loan=loan, n=1)
        line.status = ScheduleLineStatus.POSTED
        line.posted_journal = loan.disbursement_entry
        line.save()  # scheduled → posted: allowed
        return line


# ---- acceptance: the migration applies -----------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_migration_rolls_back_and_applies() -> None:
    tables = {"finance_loanscheduleversion", TABLE}
    assert tables <= set(connection.introspection.table_names())
    executor = MigrationExecutor(connection)
    executor.migrate([("finance", "0007_loan_financed_asset_ref")])
    assert not tables & set(connection.introspection.table_names())
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(executor.loader.graph.leaf_nodes())
    assert tables <= set(connection.introspection.table_names())
    with connection.cursor() as cursor:
        assert is_partitioned(cursor, TABLE)


def test_line_table_is_hash_partitioned_into_sixteen() -> None:
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT pg_get_partkeydef('{TABLE}'::regclass)")
        assert cursor.fetchone()[0] == "HASH (organisation_id)"
        assert children(cursor, TABLE) == [f"{TABLE}_p{n:02d}" for n in range(16)]
        cursor.execute(
            "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE conrelid = %s::regclass AND contype = 'p'",
            [TABLE],
        )
        assert cursor.fetchone()[0] == "PRIMARY KEY (organisation_id, id)"
        assert partitions.convert_to_partitioned(cursor) is False  # converting twice: no-op


def test_money_columns_are_numeric_18_2() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT column_name, numeric_precision, numeric_scale FROM information_schema.columns "
            "WHERE table_name = %s AND data_type = 'numeric' ORDER BY column_name",
            [TABLE],
        )
        rows = cursor.fetchall()
    names = [
        "closing",
        "cumulative_interest",
        "extra",  # FN-02-T14
        "interest",
        "opening",
        "payment",
        "principal",
    ]
    assert rows == [(name, 18, 2) for name in names]


# ---- versions --------------------------------------------------------------------------------


def test_create_version_stores_the_engine_lines() -> None:
    org = chart_org()
    loan = car_loan(org)
    schedule = _schedule(loan)
    version = create_version(loan, schedule, "First schedule")
    with org_context(org):
        lines = list(version.lines.order_by("n"))
    assert (version.version, version.active, version.reason) == (1, True, "First schedule")
    assert len(lines) == 60
    first, last = lines[0], lines[-1]
    assert (first.n, first.due, first.date) == (1, dt.date(2026, 12, 1), dt.date(2026, 12, 1))
    assert (first.payment, first.opening) == (D("692.88"), D("35000.00"))
    assert first.status == ScheduleLineStatus.SCHEDULED and first.posted_journal is None
    assert last.closing == D("0.00")
    assert last.cumulative_interest == schedule.total_interest
    assert {line.organisation_id for line in lines} == {org.pk}


def test_each_recalculation_is_a_new_active_version_with_its_reason_audited() -> None:
    org = chart_org()
    loan = car_loan(org)
    first = create_version(loan, _schedule(loan), "First schedule")
    second = create_version(loan, _schedule(loan), "Rate change from 2027-06-01")
    with org_context(org):
        rows = list(LoanScheduleVersion.objects.filter(loan=loan).values_list("version", "active"))
        events = AuditEvent.objects.filter(
            action="finance.loanscheduleversion.created", object_id=str(second.public_id)
        )
        assert events.count() == 1
        assert events.get().changes["reason"] == [None, "Rate change from 2027-06-01"]
    assert sorted(rows) == [(1, False), (2, True)]
    first.refresh_from_db()
    assert first.active is False


def test_one_active_version_per_loan() -> None:
    org = chart_org()
    loan = car_loan(org)
    create_version(loan, _schedule(loan), "First schedule")
    with org_context(org), pytest.raises(IntegrityError, match="finance_schedule_one_active"):
        LoanScheduleVersion(organisation=org, loan=loan, version=2, reason="Second").save()


def test_version_numbers_are_unique_per_loan() -> None:
    org = chart_org()
    loan = car_loan(org)
    create_version(loan, _schedule(loan), "First schedule")
    other = car_loan(org, reference="VL-2026-0419")
    create_version(other, _schedule(other), "First schedule")  # 1 again: another loan
    with org_context(org), pytest.raises(IntegrityError, match="finance_schedule_version_unique"):
        LoanScheduleVersion(
            organisation=org, loan=loan, version=1, reason="Again", active=False
        ).save()


def test_line_numbers_are_unique_per_version_and_posted_lines_need_their_journal() -> None:
    org = chart_org()
    loan = car_loan(org)
    version = create_version(loan, _schedule(loan), "First schedule")
    with org_context(org):
        line = version.lines.get(n=1)
        values = {
            f: getattr(line, f)
            for f in ("due", "date", "opening", "payment", "interest", "principal", "closing")
        }
        extra = {"cumulative_interest": line.cumulative_interest}
        with pytest.raises(IntegrityError, match="line_n_unique"), transaction.atomic():
            LoanScheduleLine(version=version, n=1, **values, **extra).save()
        with pytest.raises(IntegrityError, match="journal_when_posted"), transaction.atomic():
            LoanScheduleLine.objects.filter(organisation=org, id=line.id).update(
                status=ScheduleLineStatus.POSTED
            )


# ---- posted lines are immutable ------------------------------------------------------------


def test_the_model_refuses_to_change_or_delete_a_posted_line() -> None:
    org = chart_org()
    line = _posted_line(org)
    with org_context(org):
        line.payment = D("1.00")
        with pytest.raises(ScheduleLineLocked) as refused:
            line.save()
        assert refused.value.code == "finance.schedule.line_posted"
        with pytest.raises(ScheduleLineLocked):
            line.delete()


def test_the_database_refuses_to_change_or_delete_a_posted_line() -> None:
    org = chart_org()
    line = _posted_line(org)
    (child,) = _homes(org)
    with org_context(org):
        with pytest.raises(DatabaseError, match="is posted"), transaction.atomic():
            LoanScheduleLine.objects.filter(organisation=org, id=line.id).update(
                status=ScheduleLineStatus.SCHEDULED, posted_journal=None
            )
        for sql in (
            f'UPDATE "{child}" SET payment = 1 WHERE organisation_id = %s AND n = 1',  # noqa: S608
            f'DELETE FROM "{TABLE}" WHERE organisation_id = %s AND n = 1',  # noqa: S608
        ):
            with (
                pytest.raises(DatabaseError, match="is posted"),
                transaction.atomic(),
                connection.cursor() as cursor,
            ):
                cursor.execute(sql, [org.pk])
        # Scheduled lines stay editable (the engine and FN-03 posting work on them).
        assert LoanScheduleLine.objects.filter(organisation=org, n=2).update(
            status=ScheduleLineStatus.SKIPPED
        )


# ---- partitioning by organisation ----------------------------------------------------------


def test_an_organisations_lines_land_in_its_hash_partition() -> None:
    orgs = [Organisation.objects.create(name=f"Client {n} Inc.") for n in range(8)]
    for org in orgs:
        loan = car_loan(org, provision=False, bank_account=None, term_months=12)
        create_version(loan, _schedule(loan), "First schedule")
    homes = {org.pk: _homes(org) for org in orgs}
    for org in orgs:
        assert homes[org.pk] == {_hash_home(org)}, org.name
    assert len({next(iter(h)) for h in homes.values()}) > 2


def test_rls_holds_on_a_partition_addressed_directly() -> None:
    mine = Organisation.objects.create(name="Maple Bakery Inc.")
    theirs = Organisation.objects.create(name="Birch Holdings Inc.")
    for org in (mine, theirs):
        loan = car_loan(org, provision=False, bank_account=None, term_months=12)
        create_version(loan, _schedule(loan), "First schedule")
    (child,) = _homes(theirs)
    role = f"numo9_part_probe_{uuid.uuid4().hex[:8]}"
    with connection.cursor() as cursor:
        cursor.execute(f"CREATE ROLE {role} NOLOGIN NOSUPERUSER NOBYPASSRLS")
        cursor.execute(f"GRANT USAGE ON SCHEMA public TO {role}")
        cursor.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {role}")
        cursor.execute(f"SET LOCAL ROLE {role}")
        try:
            with org_context(mine):
                cursor.execute(
                    f'SELECT count(*) FROM "{child}" WHERE organisation_id = %s',  # noqa: S608
                    [theirs.pk],
                )
                assert cursor.fetchone()[0] == 0
                cursor.execute(f"SELECT count(*) FROM {TABLE}")  # noqa: S608
                assert cursor.fetchone()[0] == 12  # my own lines only
                cursor.execute("SELECT count(*) FROM finance_loanscheduleversion")
                assert cursor.fetchone()[0] == 1
        finally:
            cursor.execute("RESET ROLE")
