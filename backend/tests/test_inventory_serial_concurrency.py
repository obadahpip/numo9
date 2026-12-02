"""H-06-T06 — a serial exists in one location and is issued once, under concurrency.

Acceptance: two transactions issuing the same serial number at the same time — exactly one
succeeds, the other is refused (``inventory.serial.not_in_stock``), and the serial is issued once
(one outbound link). The serial rows are read FOR UPDATE (in id order) before they are checked,
so the second transaction waits for the first and sees its result; the test runs without the
costing session's item lock (the fixed-cost stub) and slows the check down, so only the serial
row lock can keep the two apart. The same holds for two receipts of one new serial at two
locations (one location only)."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection

from numo9.inventory.costing import FixedCostStub, using_costing_service
from numo9.inventory.models import (
    InventoryError,
    SerialNumber,
    SerialStatus,
    StockMovementSerial,
)
from numo9.inventory.tracking import TrackingSession
from numo9.tenancy.context import org_context
from tests.tracking_helpers import record, serial, serials, tracking_books

pytestmark = pytest.mark.django_db(transaction=True)


def run_together(*jobs: Callable[[], Any]) -> list[Any]:
    """Run the jobs in threads (own database connections), started together."""
    barrier = threading.Barrier(len(jobs))
    results: list[Any] = [None] * len(jobs)

    def runner(index: int, job: Callable[[], Any]) -> None:
        try:
            barrier.wait()
            results[index] = job()
        except Exception as error:  # noqa: BLE001 - the test inspects it
            results[index] = error
        finally:
            connection.close()

    threads = [threading.Thread(target=runner, args=(i, j)) for i, j in enumerate(jobs)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    return results


@pytest.fixture
def slow(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hold the serials a while after checking them (before they are written)."""
    original = TrackingSession._plan_serials

    def slowed(self: TrackingSession, *args: Any, **kwargs: Any) -> None:
        original(self, *args, **kwargs)
        time.sleep(0.5)

    monkeypatch.setattr(TrackingSession, "_plan_serials", slowed)


def test_concurrent_issue_of_the_same_serial_one_succeeds(slow: None) -> None:
    books = tracking_books()
    # Two units on hand: the stock level alone lets both issues through.
    record(books, "saw", "2", serials("SN-042", "SN-043"))

    def sell() -> Any:
        return record(books, "saw", "-1", serials("SN-042"))

    with using_costing_service(FixedCostStub()):
        results = run_together(sell, sell)
    won = [r for r in results if not isinstance(r, Exception)]
    lost = [r for r in results if isinstance(r, InventoryError)]
    assert len(won) == 1 and len(lost) == 1, results
    assert lost[0].error_list[0].code == "inventory.serial.not_in_stock"
    sold = serial(books, "SN-042")
    assert (sold.status, sold.location) == (SerialStatus.ISSUED, None)
    with org_context(books["org"]):
        outbound = StockMovementSerial.objects.filter(
            serial=sold, movement__base_qty__lt=Decimal(0)
        )
        assert outbound.count() == 1


def test_concurrent_receipts_of_one_new_serial_keep_one_location(slow: None) -> None:
    books = tracking_books()

    def receive(where: str) -> Callable[[], Any]:
        return lambda: record(books, "saw", "1", serials("SN-777"), where=where)

    with using_costing_service(FixedCostStub()):
        results = run_together(receive("main"), receive("store"))
    won = [r for r in results if not isinstance(r, Exception)]
    lost = [r for r in results if isinstance(r, Exception)]
    assert len(won) == 1 and len(lost) == 1, results
    # The loser either waited and saw it in stock, or hit the (item, number) unique index.
    assert isinstance(lost[0], InventoryError | IntegrityError), lost
    with org_context(books["org"]):
        (only,) = SerialNumber.objects.filter(item=books["saw"], number="SN-777")
        assert only.status == SerialStatus.IN_STOCK and only.location is not None
