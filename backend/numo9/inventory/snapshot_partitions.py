"""``inventory_stockdailysnapshot`` range-partitioned by month on ``date`` (H-10-T02, ADR-0005).

The daily snapshots grow with every stocked item × location × day, and their retention is by age
(daily rows for three years, month-end rows beyond — ``numo9.inventory.snapshots.compact``), so
they follow the **audit events' layout** (ADR-0005 §1), not the hash layout of the journal lines:
a parent ``PARTITION BY RANGE (date)`` with one child per calendar month,
``inventory_stockdailysnapshot_pYYYYMMDD`` (the first day of the month), and
``inventory_stockdailysnapshot_default`` for anything outside the created months.

- Every per-organisation query over a window reads only the months it covers (partition pruning
  on ``date``); the primary key ``(organisation, date, item, location)`` is a partitioned index.
- Compaction deletes inside old months only, so vacuum stays per month; whole months could
  be detached later like the audit months (not needed: month-end rows are kept for good).
- ``ensure_months(cursor, first, last)`` creates missing months before rows are written (a row of
  a month without its child would land in the default partition and block creating the month);
  the nightly job keeps the current month through month + 3 ready (``MONTHS_AHEAD``) and reports
  rows in the default partition. DDL runs under a transaction advisory lock; a month that can't be
  created (rows of it already in the default) is logged and its rows stay in the default.
- Row-level security: the parent's forced policy is copied onto every child as it is created (a
  child addressed directly is checked against its own policies, ``numo9.partitioning``), and the
  child's indexes are named after the parent's.
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import Any

from django.db import transaction

from numo9.partitioning import (
    apply_rls,
    children,
    name_child_indexes,
    rebuild_as_partitioned,
    rls_of,
)

logger = logging.getLogger(__name__)

TABLE = "inventory_stockdailysnapshot"
DEFAULT_PARTITION = f"{TABLE}_default"
#: Months kept ready after the current one (as the audit events, ADR-0005 §3).
MONTHS_AHEAD = 3
#: Months created behind the current one when the table is converted: a 365-day window never
#: needs DDL at request time.
MONTHS_BEHIND = 13
#: Transaction advisory lock serialising snapshot partition DDL ("SNPP").
LOCK_KEY = 0x534E5050


def month_start(day: dt.date) -> dt.date:
    return dt.date(day.year, day.month, 1)


def add_months(month: dt.date, count: int) -> dt.date:
    index = month.year * 12 + month.month - 1 + count
    return dt.date(index // 12, index % 12 + 1, 1)


def partition_name(month: dt.date) -> str:
    return f"{TABLE}_p{month:%Y%m%d}"


def _secure(cursor: Any, child: str) -> None:
    rls, policies = rls_of(cursor, TABLE)
    apply_rls(cursor, child, rls, policies)
    name_child_indexes(cursor, TABLE, child)


def create_month(cursor: Any, month: dt.date, existing: set[str] | None = None) -> bool:
    """Create one month's child; False when it already exists."""
    month = month_start(month)
    name = partition_name(month)
    if name in (existing if existing is not None else set(children(cursor, TABLE))):
        return False
    cursor.execute(
        f'CREATE TABLE "{name}" PARTITION OF "{TABLE}" '
        f"FOR VALUES FROM ('{month:%Y-%m-%d}') TO ('{add_months(month, 1):%Y-%m-%d}')"
    )
    _secure(cursor, name)
    return True


def ensure_months(cursor: Any, first: dt.date, last: dt.date) -> list[str]:
    """Every month from ``first`` through ``last`` has its child (the names created)."""
    existing = set(children(cursor, TABLE))
    wanted = []
    month = month_start(first)
    while month <= last:
        if partition_name(month) not in existing:
            wanted.append(month)
        month = add_months(month, 1)
    if not wanted:
        return []
    created: list[str] = []
    cursor.execute("SELECT pg_advisory_xact_lock(%s)", [LOCK_KEY])
    existing = set(children(cursor, TABLE))  # another transaction may have made them meanwhile
    for month in wanted:
        try:
            with transaction.atomic():
                if create_month(cursor, month, existing):
                    created.append(partition_name(month))
        except Exception:  # rows of that month already in the default partition
            logger.exception("snapshot partition %s could not be created", month)
    return created


def default_rows(cursor: Any) -> int:
    if DEFAULT_PARTITION not in children(cursor, TABLE):
        return 0
    cursor.execute(f'SELECT count(*) FROM "{DEFAULT_PARTITION}"')  # noqa: S608 — fixed name
    return int(cursor.fetchone()[0])


def convert_to_partitioned(cursor: Any, today: dt.date | None = None) -> bool:
    """Rebuild the snapshot table as the monthly-partitioned parent; False if already done."""
    today = today or dt.date.today()
    current = month_start(today)

    def make_children(cursor: Any) -> None:
        cursor.execute(f'CREATE TABLE "{DEFAULT_PARTITION}" PARTITION OF "{TABLE}" DEFAULT')
        month = add_months(current, -MONTHS_BEHIND)
        while month <= add_months(current, MONTHS_AHEAD):
            create_month(cursor, month)
            month = add_months(month, 1)

    # rebuild_as_partitioned applies the parent's RLS on every child it finds afterwards and
    # names their indexes; create_month's own _secure runs before the parent has its policy.
    return rebuild_as_partitioned(cursor, TABLE, "RANGE (date)", make_children)
