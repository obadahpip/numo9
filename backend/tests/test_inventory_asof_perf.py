"""H-03-T06 — as-of on hand on 1,000,000 stock movements answers in under 50 ms.

One organisation with 100 tracked items at 5 locations and 2,000 movements per item × location
(1M rows over three years), plus 100,000 movements of a second organisation, inserted with
``generate_series``. Measured (best of five, warm cache): on hand of an item at a location at a
date, of an item over every location, and the back-dated check's lowest on hand from a date —
each under ``BUDGET_SECONDS``; the plan of the as-of query uses ``inventory_movement_asof_idx``
(index-only scan, no sequential scan of the table).
"""

from __future__ import annotations

import datetime as dt
import time
from collections.abc import Callable
from typing import Any

import pytest
from django.db import connection

from numo9.inventory.asof import MovementLedgerProvider, on_hand_as_of
from numo9.inventory.models import StockLevel
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.inventory_helpers import location, tracked_item

pytestmark = pytest.mark.django_db

ITEMS = 100
LOCATIONS = 5
PER_PAIR = 2_000
ROWS = ITEMS * LOCATIONS * PER_PAIR
BUDGET_SECONDS = 0.050
START = dt.date(2024, 1, 1)

INSERT = """
INSERT INTO inventory_stockmovement (organisation_id, public_id, created_at, updated_at, item_id,
    location_id, date, type, base_qty, unit_cost, total_cost, source_type, source_id,
    source_line_id, description)
SELECT %(org)s, md5(%(seed)s || n)::uuid, now(), now(),
       (%(items)s::bigint[])[1 + (n %% %(n_items)s)],
       (%(locations)s::bigint[])[1 + ((n / %(n_items)s) %% %(n_locations)s)],
       %(start)s::date + (n %% 1095),
       CASE WHEN n %% 3 = 0 THEN 'issue' ELSE 'receipt' END,
       CASE WHEN n %% 3 = 0 THEN -1 ELSE 2 END,
       5, CASE WHEN n %% 3 = 0 THEN -5 ELSE 10 END, 'perf', '', '', ''
FROM generate_series(1, %(rows)s) AS n
"""


def _fill(org: Organisation, seed: str, rows: int, n_items: int) -> dict[str, Any]:
    items = [tracked_item(org, f"P-{i:04d}") for i in range(n_items)]
    places = [location(org, f"L{i}", f"Location {i}") for i in range(LOCATIONS)]
    with connection.cursor() as cursor:
        cursor.execute(
            INSERT,
            {
                "org": org.pk,
                "seed": seed,
                "items": [i.pk for i in items],
                "locations": [p.pk for p in places],
                "n_items": n_items,
                "n_locations": LOCATIONS,
                "start": START,
                "rows": rows,
            },
        )
    return {"items": items, "locations": places}


@pytest.fixture(scope="module")
def big(django_db_setup: Any, django_db_blocker: Any) -> Any:
    """Built once for the module (in its own transaction, rolled back at the end)."""
    with django_db_blocker.unblock():
        from django.db import transaction

        atomic = transaction.atomic()
        atomic.__enter__()
        try:
            org = Organisation.objects.create(name="Big Stock Ltd.")
            data = _fill(org, "big", ROWS, ITEMS)
            other = Organisation.objects.create(name="Other Stock Ltd.")
            _fill(other, "other", 100_000, 10)
            with connection.cursor() as cursor:
                cursor.execute("ANALYZE inventory_stockmovement")
                cursor.execute(
                    "SELECT count(*) FROM inventory_stockmovement WHERE organisation_id = %s",
                    [org.pk],
                )
                assert cursor.fetchone()[0] == ROWS
            yield {"org": org, **data}
        finally:
            transaction.set_rollback(True)
            atomic.__exit__(None, None, None)


def best_of(run: Callable[[], Any], times: int = 5) -> tuple[float, Any]:
    run()  # warm the cache
    best, result = float("inf"), None
    for _ in range(times):
        started = time.perf_counter()
        result = run()
        best = min(best, time.perf_counter() - started)
    return best, result


def test_as_of_query_plan_uses_the_index(big: dict[str, Any]) -> None:
    item, place = big["items"][7], big["locations"][2]
    with connection.cursor() as cursor:
        cursor.execute(
            "EXPLAIN SELECT SUM(base_qty) FROM inventory_stockmovement WHERE organisation_id = %s "
            "AND item_id = %s AND location_id = %s AND date <= %s",
            [big["org"].pk, item.pk, place.pk, dt.date(2025, 6, 30)],
        )
        plan = "\n".join(row[0] for row in cursor.fetchall())
    assert "inventory_movement_asof_idx" in plan, plan
    assert "Seq Scan" not in plan, plan


@pytest.mark.parametrize("scope", ["one location", "every location"])
def test_as_of_on_hand_under_50_ms(big: dict[str, Any], scope: str) -> None:
    item = big["items"][42]
    where = big["locations"][3] if scope == "one location" else None
    with org_context(big["org"]):
        seconds, qty = best_of(lambda: on_hand_as_of(item, dt.date(2025, 8, 15), where))
    print(f"\nas-of on hand ({scope}) on {ROWS:,} movements: {seconds * 1000:.2f} ms → {qty}")
    assert qty > 0
    assert seconds < BUDGET_SECONDS, f"{seconds * 1000:.1f} ms"


def test_back_dated_check_under_50_ms(big: dict[str, Any]) -> None:
    item, place = big["items"][9], big["locations"][1]
    with org_context(big["org"]):
        level = StockLevel(
            organisation=big["org"],
            item=item,
            location=place,
            qty_on_hand=on_hand_as_of(item, dt.date(2030, 1, 1), place),
        )
        seconds, lowest = best_of(
            lambda: MovementLedgerProvider().lowest_on_hand_from(level, dt.date(2024, 3, 1))
        )
    print(f"\nlowest on hand from a date on {ROWS:,} movements: {seconds * 1000:.2f} ms")
    assert lowest.qty > 0
    assert seconds < BUDGET_SECONDS, f"{seconds * 1000:.1f} ms"
