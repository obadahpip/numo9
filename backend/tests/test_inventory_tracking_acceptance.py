"""H-06-T13 — deliverable acceptance: **a serial exists in one location only**; traceability in
both directions.

1. The fixed story: SN-042 received at MAIN can't also be received at MTL (or again at MAIN);
   transferred to MTL it is at MTL only; sold it is nowhere; returned it is back in one location
   and sells again; the database refuses a serial in stock without a location or issued with
   one. The trace of SN-042 goes back to its receipt and forward to the sales; the batch trace
   goes forward to the customers.
2. Property (Hypothesis): any sequence of receipts, transfers, issues, returns, scrapping and
   reversals of serial numbers — through MovementService, refused operations changing nothing —
   keeps every serial at one location exactly while in stock: its movement links net to +1 at
   that location and 0 everywhere else (0 everywhere when not in stock), and the item's stock
   level at each location equals the number of its serials there. A routine run does 25
   sequences; ``NUMO9_TRACKING_PROPERTY_EXAMPLES`` raises it.
"""

from __future__ import annotations

import os
from collections import defaultdict
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.inventory.models import (
    InventoryError,
    MovementType,
    SerialNumber,
    SerialStatus,
    StockLevel,
    StockMovement,
    StockMovementSerial,
)
from numo9.inventory.movements import MovementService
from numo9.inventory.trace import batch_trace, serial_trace
from numo9.tenancy.context import org_context
from tests.tracking_helpers import (
    DAY,
    batch,
    batches,
    record,
    serial,
    serials,
    tracking_books,
    transfer,
)

pytestmark = pytest.mark.django_db
SEQUENCES = int(os.environ.get("NUMO9_TRACKING_PROPERTY_EXAMPLES", "25"))
NUMBERS = ("SN-1", "SN-2", "SN-3")
PLACES = ("main", "store")


@pytest.fixture
def books() -> dict[str, Any]:
    return tracking_books()


def refused(*args: Any, **kwargs: Any) -> str:
    with pytest.raises(InventoryError) as error:
        record(*args, **kwargs)
    return str(error.value.error_list[0].code)


def where(books: dict[str, Any], number: str) -> tuple[str, str | None]:
    found = serial(books, number)
    return (found.status, found.location.code if found.location is not None else None)


def test_a_serial_exists_in_one_location_only(books: dict[str, Any]) -> None:
    record(books, "saw", "1", serials("SN-042"))
    assert where(books, "SN-042") == ("in_stock", "MAIN")
    assert (
        refused(books, "saw", "1", serials("SN-042"), where="store") == "inventory.serial.in_stock"
    )
    assert refused(books, "saw", "1", serials("SN-042")) == "inventory.serial.in_stock"
    transfer(books, "saw", "1", serials("SN-042"))
    assert where(books, "SN-042") == ("in_stock", "MTL")
    assert refused(books, "saw", "-1", serials("SN-042")) == "inventory.serial.other_location"
    record(books, "saw", "-1", serials("SN-042"), where="store")
    assert where(books, "SN-042") == ("issued", None)
    assert refused(books, "saw", "-1", serials("SN-042"), where="store") == (
        "inventory.serial.not_in_stock"
    )
    record(books, "saw", "1", serials("SN-042"), kind=MovementType.ISSUE, cost="410.00")
    assert where(books, "SN-042") == ("in_stock", "MAIN")  # the return re-enters stock
    record(books, "saw", "-1", serials("SN-042"))
    with org_context(books["org"]):
        with transaction.atomic(), pytest.raises(IntegrityError):
            SerialNumber._base_manager.filter(number="SN-042").update(status=SerialStatus.IN_STOCK)
        with transaction.atomic(), pytest.raises(IntegrityError):
            SerialNumber._base_manager.filter(number="SN-042").update(location=books["main"])
    trace = serial_trace(serial(books, "SN-042"))
    assert trace["origin"]["type"] == "receipt"  # backward: where it came from
    assert [r["type"] for r in trace["chain"]] == [
        "receipt",
        "transfer_out",
        "issue",
        "issue",
        "issue",
    ]
    assert [r["qty"] for r in trace["forward"]] == ["1", "-1", "1", "-1"]


def test_batch_traceability_forward(books: dict[str, Any]) -> None:
    record(books, "stain", "10", batches(("L-1", "10", None, "2027-06-01")))
    record(books, "stain", "-4")
    with org_context(books["org"]):
        found = batch_trace(batch(books, "L-1"), DAY)
    assert found["received"] == "10" and found["batch"]["on_hand"] == "6"
    assert [r["qty"] for r in found["forward"]] == ["-4"]


# ---- property -----------------------------------------------------------------------------------

OPS = st.one_of(
    st.tuples(st.just("receive"), st.sampled_from(NUMBERS), st.sampled_from(PLACES)),
    st.tuples(st.just("issue"), st.sampled_from(NUMBERS), st.sampled_from(PLACES)),
    st.tuples(st.just("return"), st.sampled_from(NUMBERS), st.sampled_from(PLACES)),
    st.tuples(st.just("scrap"), st.sampled_from(NUMBERS), st.sampled_from(PLACES)),
    st.tuples(st.just("transfer"), st.sampled_from(NUMBERS), st.sampled_from(PLACES)),
    st.tuples(st.just("reverse_last"), st.just(""), st.just("")),
)


def run(books: dict[str, Any], op: tuple[str, str, str]) -> None:
    kind, number, place = op
    other = "store" if place == "main" else "main"
    try:
        with transaction.atomic():
            if kind == "receive":
                record(books, "saw", "1", serials(number), where=place)
            elif kind == "issue":
                record(books, "saw", "-1", serials(number), where=place)
            elif kind == "return":
                record(books, "saw", "1", serials(number), where=place, kind=MovementType.ISSUE)
            elif kind == "scrap":
                record(
                    books, "saw", "-1", serials(number), where=place, kind=MovementType.ADJUSTMENT
                )
            elif kind == "transfer":
                transfer(books, "saw", "1", serials(number), src=place, dst=other)
            else:
                with org_context(books["org"]):
                    last = (
                        StockMovement.objects.filter(
                            item=books["saw"], reversal_of__isnull=True, reversed_by__isnull=True
                        )
                        .order_by("-pk")
                        .first()
                    )
                    if last is None:
                        return
                    MovementService.reverse(
                        [last], date=DAY, reason="Property", user=books["owner"]
                    )
    except InventoryError:
        pass  # refused: nothing changed (the savepoint rolled back)


def check(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        net: dict[tuple[str, int], Decimal] = defaultdict(Decimal)
        for link in StockMovementSerial.objects.select_related("serial", "movement"):
            sign = Decimal(1) if Decimal(link.movement.base_qty) > 0 else Decimal(-1)
            net[(link.serial.number, link.movement.location_id)] += sign
        held: dict[int, int] = defaultdict(int)
        for found in SerialNumber.objects.filter(item=books["saw"]):
            places = {loc for (num, loc), qty in net.items() if num == found.number and qty != 0}
            if found.status == SerialStatus.IN_STOCK:
                assert found.location_id is not None
                assert places == {found.location_id}, (found.number, places)
                assert net[(found.number, found.location_id)] == 1
                held[found.location_id] += 1
            else:
                assert found.location_id is None and places == set(), (found.number, places)
        for level in StockLevel.objects.filter(item=books["saw"]):
            assert Decimal(level.qty_on_hand) == held[level.location_id], level


@settings(
    max_examples=SEQUENCES,
    deadline=None,
    suppress_health_check=[
        HealthCheck.function_scoped_fixture,
        HealthCheck.too_slow,
        HealthCheck.data_too_large,
    ],
)
@given(ops=st.lists(OPS, min_size=1, max_size=10))
def test_property_serials_stay_in_one_location(books: dict[str, Any], ops: list[Any]) -> None:
    with transaction.atomic():  # each example in its own savepoint, rolled back
        for op in ops:
            run(books, op)
        check(books)
        transaction.set_rollback(True)


def test_property_checker_sees_a_broken_serial(books: dict[str, Any]) -> None:
    record(books, "saw", "1", serials("SN-1"))
    with org_context(books["org"]):
        SerialNumber._base_manager.filter(number="SN-1").update(location=books["store"])
    with pytest.raises(AssertionError):
        check(books)
