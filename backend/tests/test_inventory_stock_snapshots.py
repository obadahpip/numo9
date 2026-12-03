"""H-10-T02 — ``StockDailySnapshot`` (org, date, item, location, qty, value), the nightly job and
the backfill command.

Acceptance: the snapshot equals the as-of on hand (and the valuation's Σ movement cost) for sample
dates — after receipts, issues, a transfer and a back-dated movement; rows are sparse (absent = 0);
a back-dated movement marks the snapshots changed in its own transaction and the next build
repairs them; the backfill command builds the past month by month and is idempotent; the table
is range-partitioned by month with a default partition and forced RLS on every partition; daily
rows older than three years are kept for month-ends only; the nightly job is on the beat
schedule."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest
from django.conf import settings as django_settings
from django.core.management import call_command
from django.db import connection
from django.db.models import Sum

from numo9.inventory import snapshot_partitions as parts
from numo9.inventory import snapshots
from numo9.inventory.analytics_models import SnapshotState, StockDailySnapshot
from numo9.inventory.asof import on_hand_as_of
from numo9.inventory.models import MovementType, StockMovement
from numo9.inventory.movements import MovementLine, MovementService
from numo9.partitioning import children, is_partitioned
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.inventory_books import stock_books
from tests.inventory_helpers import location, tracked_item

pytestmark = pytest.mark.django_db
D = Decimal
TODAY = dt.date(2026, 12, 3)


def day(month: int, number: int, year: int = 2026) -> dt.date:
    return dt.date(year, month, number)


def move(books: dict[str, Any], when: dt.date, *lines: tuple[str, str, str, str]) -> None:
    """Lines of (item key, location key, quantity, type) recorded through the movement service;
    receipts at 5.00, issues at the costing's cost."""
    org = books["org"]
    built = []
    for item, where, qty, kind in lines:
        receipt = kind in (MovementType.RECEIPT, MovementType.TRANSFER_IN)
        built.append(
            MovementLine(
                books[item],
                books[where],
                D(qty),
                kind,
                unit_cost=D("5.00") if kind == MovementType.RECEIPT else None,
                contra_account=books["grni"] if receipt else books["cogs"],
            )
        )
    with org_context(org):
        MovementService.record(
            built,
            date=when,
            source_type="tests.snapshot",
            source_id=uuid.uuid4().hex[:12],
            user=books["owner"],
        )


@pytest.fixture
def books() -> dict[str, Any]:
    books = stock_books()
    books["table"] = tracked_item(books["org"], "TB-200", name="Oak table")
    move(books, day(10, 1), ("chair", "main", "40", MovementType.RECEIPT))
    move(books, day(10, 3), ("table", "store", "6", MovementType.RECEIPT))
    move(books, day(10, 5), ("chair", "main", "-12", MovementType.ISSUE))
    move(
        books,
        day(10, 8),
        ("chair", "main", "-10", MovementType.TRANSFER_OUT),
        ("chair", "store", "10", MovementType.TRANSFER_IN),
    )
    move(books, day(10, 20), ("table", "store", "-6", MovementType.ISSUE))
    move(books, day(10, 25), ("chair", "main", "-18", MovementType.ISSUE))  # main back to 0
    return books


def _movement_value(books: dict[str, Any], item: str, where: str, when: dt.date) -> Decimal:
    with org_context(books["org"]):
        total = StockMovement.objects.filter(
            item=books[item], location=books[where], date__lte=when
        ).aggregate(v=Sum("total_cost"))["v"]
    return D(total or 0)


def _check_sample_dates(books: dict[str, Any], dates: list[dt.date]) -> int:
    org, checked = books["org"], 0
    for when in dates:
        for item in ("chair", "table"):
            for where in ("main", "store"):
                qty, value = snapshots.on_hand(org, books[item], books[where], when)
                with org_context(org):
                    assert qty == on_hand_as_of(books[item], when, books[where]), (
                        item,
                        where,
                        when,
                    )
                assert value == _movement_value(books, item, where, when), (item, where, when)
                checked += 1
    return checked


SAMPLES = [day(9, 30), day(10, 1), day(10, 4), day(10, 5), day(10, 8), day(10, 19), day(10, 20),
           day(10, 24), day(10, 25), day(10, 31)]  # fmt: skip


def test_the_snapshot_equals_the_as_of_on_hand_for_sample_dates(books: dict[str, Any]) -> None:
    org = books["org"]
    done = snapshots.ensure(org, day(9, 30), day(10, 31), today=TODAY)
    assert done.ranges == [(day(9, 30), day(10, 31))]
    assert _check_sample_dates(books, SAMPLES) == 40
    with org_context(org):
        rows = StockDailySnapshot.objects.filter(item=books["chair"], location=books["main"])
        # Sparse: from Oct 1 to Oct 24 (40, 28, 18 on hand), nothing once it is 0 on Oct 25.
        assert rows.count() == 24
        assert not rows.filter(date__gte=day(10, 25)).exists()
        store = StockDailySnapshot.objects.get(
            date=day(10, 8), item=books["chair"], location=books["store"]
        )
        assert (store.qty, store.value) == (D(10), D("50.00"))  # transferred at cost
    state = SnapshotState._base_manager.get(organisation=org)
    assert (state.first_date, state.last_date, state.dirty_from) == (day(9, 30), day(10, 31), None)
    assert snapshots.ensure(org, day(10, 1), day(10, 31), today=TODAY).ranges == []  # covered


def test_a_back_dated_movement_marks_the_snapshots_and_the_next_build_repairs_them(
    books: dict[str, Any],
) -> None:
    org = books["org"]
    snapshots.ensure(org, day(10, 1), day(10, 31), today=TODAY)
    move(books, day(10, 10), ("table", "main", "3", MovementType.RECEIPT))  # back-dated
    assert SnapshotState._base_manager.get(organisation=org).dirty_from == day(10, 10)
    move(books, day(10, 30), ("table", "main", "-1", MovementType.ISSUE))  # later: no change
    assert SnapshotState._base_manager.get(organisation=org).dirty_from == day(10, 10)
    assert snapshots.on_hand(org, books["table"], books["main"], day(10, 12))[0] == 0  # stale
    done = snapshots.ensure(org, day(10, 1), day(10, 31), today=TODAY)
    assert done.ranges == [(day(10, 10), day(10, 31))]
    assert _check_sample_dates(books, [*SAMPLES, day(10, 10), day(10, 29), day(10, 30)]) == 52
    assert SnapshotState._base_manager.get(organisation=org).dirty_from is None


def test_the_backfill_command_builds_the_past_and_is_idempotent(books: dict[str, Any]) -> None:
    org = books["org"]
    call_command("backfill_stock_snapshots", "--org", str(org.public_id), "--to", "2026-11-30")
    state = SnapshotState._base_manager.get(organisation=org)
    assert (state.first_date, state.last_date) == (day(10, 1), day(11, 30))  # first movement on
    with org_context(org):
        first = sorted(StockDailySnapshot.objects.values_list("date", "item", "location", "qty"))
    call_command("backfill_stock_snapshots", "--org", str(org.public_id), "--to", "2026-11-30")
    with org_context(org):
        again = sorted(StockDailySnapshot.objects.values_list("date", "item", "location", "qty"))
    assert again == first and len(first) > 0
    assert _check_sample_dates(books, [*SAMPLES[1:], day(11, 15), day(11, 30)]) == 44


def test_the_table_is_partitioned_by_month_with_rls_on_every_partition(
    books: dict[str, Any],
) -> None:
    with connection.cursor() as cursor:
        assert is_partitioned(cursor, parts.TABLE)
        names = children(cursor, parts.TABLE)
        assert parts.DEFAULT_PARTITION in names
        assert parts.partition_name(day(12, 1)) in names  # the current month
        assert parts.partition_name(dt.date(2027, 3, 1)) in names  # month + 3
        # A far month is created before its rows are written (never into the default).
        snapshots.backfill(books["org"], day(10, 1), day(10, 2), today=TODAY)
        snapshots.ensure(books["org"], dt.date(2019, 5, 30), dt.date(2019, 6, 2), today=TODAY)
        names = children(cursor, parts.TABLE)
        assert parts.partition_name(dt.date(2019, 6, 1)) in names
        assert parts.default_rows(cursor) == 0
        cursor.execute(
            "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity, "
            "(SELECT count(*) FROM pg_policies p WHERE p.tablename = c.relname) "
            "FROM pg_class c WHERE c.relkind IN ('r', 'p') "
            "AND (c.relname = %s OR c.relname LIKE %s)",
            [parts.TABLE, f"{parts.TABLE}_p%"],
        )
        found = cursor.fetchall()
    assert found and all(row[1] and row[2] and row[3] == 1 for row in found), found


def test_rls_holds_on_a_partition_addressed_directly(books: dict[str, Any]) -> None:
    other = Organisation.objects.create(name="Birch Holdings Inc.")
    with org_context(other):  # a bare movement row is enough for a snapshot
        StockMovement(
            organisation=other,
            item=tracked_item(other),
            location=location(other, "MAIN", "Main"),
            date=day(10, 1),
            type=MovementType.RECEIPT,
            base_qty=D(5),
        ).save()
    theirs = {"org": other}
    snapshots.ensure(books["org"], day(10, 1), day(10, 2), today=TODAY)
    snapshots.ensure(other, day(10, 1), day(10, 2), today=TODAY)
    child = parts.partition_name(day(10, 1))
    role = f"numo9_snap_probe_{uuid.uuid4().hex[:8]}"
    with connection.cursor() as cursor:
        cursor.execute(f"CREATE ROLE {role} NOLOGIN NOSUPERUSER NOBYPASSRLS")
        cursor.execute(f"GRANT USAGE ON SCHEMA public TO {role}")
        cursor.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {role}")
        cursor.execute(f"SET LOCAL ROLE {role}")
        try:
            with org_context(books["org"]):
                cursor.execute(
                    f'SELECT count(*) FROM "{child}" WHERE organisation_id = %s',  # noqa: S608
                    [theirs["org"].pk],
                )
                assert cursor.fetchone()[0] == 0
                cursor.execute(f"SELECT count(DISTINCT organisation_id) FROM {parts.TABLE}")  # noqa: S608
                assert cursor.fetchone()[0] == 1
        finally:
            cursor.execute("RESET ROLE")


def test_daily_rows_older_than_three_years_are_kept_for_month_ends_only(
    books: dict[str, Any],
) -> None:
    org = books["org"]
    old = dt.date(2023, 10, 1)
    move(books, old, ("table", "main", "2", MovementType.RECEIPT))
    assert snapshots.retention_cutoff(TODAY) == dt.date(2023, 12, 1)
    snapshots.ensure(org, dt.date(2023, 10, 1), dt.date(2023, 12, 3), today=TODAY)
    with org_context(org):
        dates = sorted(
            StockDailySnapshot.objects.filter(item=books["table"]).values_list("date", flat=True)
        )
    assert dates == [dt.date(2023, 10, 31), dt.date(2023, 11, 30), dt.date(2023, 12, 1),
                     dt.date(2023, 12, 2), dt.date(2023, 12, 3)]  # fmt: skip
    # A year later the December dailies age out: compact keeps the month-end.
    later = dt.date(2027, 1, 5)
    assert snapshots.compact(org, later) == 3
    assert snapshots.on_hand(org, books["table"], books["main"], dt.date(2023, 11, 30))[0] == 2


def test_the_nightly_job_is_scheduled_and_builds_through_yesterday(books: dict[str, Any]) -> None:
    from numo9.inventory.tasks import stock_snapshots

    assert django_settings.CELERY_BEAT_SCHEDULE[snapshots.JOB]["task"] == snapshots.JOB
    assert stock_snapshots.name == snapshots.JOB
    first = snapshots.nightly(today=day(11, 1))
    assert first["organisations"] == 1 and first["failed"] == 0 and first["default_rows"] == 0
    state = SnapshotState._base_manager.get(organisation=books["org"])
    assert (state.first_date, state.last_date) == (day(10, 25), day(10, 31))
    again = snapshots.nightly(today=day(11, 1))
    assert again["rows"] == first["rows"]  # rebuilds the same last days: idempotent
    assert _check_sample_dates(books, [day(10, 25), day(10, 31)]) == 8
