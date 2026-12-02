"""H-06-T05 — movement line linkage (StockMovementBatch / StockMovementSerial) and validation in
MovementService.

Acceptance: a receipt of a serial item without its serial numbers is refused
(``inventory.tracking.serials_required``). Besides: receipts name serials (created in stock at the
location) or batches (created with their dates, level per location); issues take serials in stock
at the location (issued; a negative adjustment scraps) and batches with enough there; counts and
quantities must match; transfers move serials and batch levels between locations and their
reversal moves them back; a return of a sold serial re-enters stock; the batches / serials chosen
for a source line (LineTracking) are used once; a stock adjustment carries its lines' tracking."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.documents import post_adjustment, reverse_document
from numo9.inventory.models import (
    AdjustmentReason,
    InventoryError,
    LineTracking,
    MovementType,
    SerialStatus,
    StockAdjustment,
    StockAdjustmentLine,
    StockMovementBatch,
    StockMovementSerial,
)
from numo9.inventory.movements import MovementService
from numo9.inventory.reasons import ensure_reasons
from numo9.inventory.tracking import Tracking, TrackingConflict
from numo9.tenancy.context import org_context
from tests.tracking_helpers import (
    DAY,
    batch,
    batches,
    level,
    record,
    serial,
    serials,
    tracking_books,
    transfer,
)

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    return tracking_books()


def refused(code: str, *args: Any, **kwargs: Any) -> InventoryError:
    with pytest.raises(InventoryError) as error:
        record(*args, **kwargs)
    codes = [e.code for e in error.value.error_list]
    assert codes == [code], error.value
    return error.value


# ---- serials -----------------------------------------------------------------------------------


def test_receipt_of_a_serial_item_without_serials_is_refused(books: dict[str, Any]) -> None:
    error = refused("inventory.tracking.serials_required", books, "saw", "2")
    assert "enter its 2 serial numbers" in str(error.messages[0])
    with org_context(books["org"]):
        assert not books["saw"].stock_movements.exists()


def test_receipt_creates_serials_in_stock_and_links_them(books: dict[str, Any]) -> None:
    done = record(books, "saw", "2", serials("SN-001", "SN-002"))
    (movement,) = done.movements
    for number in ("SN-001", "SN-002"):
        found = serial(books, number)
        assert (found.status, found.location, found.last_movement) == (
            SerialStatus.IN_STOCK,
            books["main"],
            movement,
        )
    with org_context(books["org"]):
        linked = StockMovementSerial.objects.filter(movement=movement)
        assert sorted(linked.values_list("serial__number", flat=True)) == ["SN-001", "SN-002"]
    assert movement.serial_ref is None  # two serials: no single reference
    single = record(books, "saw", "1", serials("SN-003")).movements[0]
    assert single.serial_ref == "SN-003"


@pytest.mark.parametrize(
    ("qty", "numbers", "code"),
    [
        ("2", ("SN-1",), "inventory.tracking.serial_count"),
        ("1.5", ("SN-1", "SN-2"), "inventory.tracking.serial_whole"),
        ("2", ("SN-1", "SN-1"), "inventory.tracking.invalid"),
    ],
)
def test_serial_counts_must_match(
    books: dict[str, Any], qty: str, numbers: tuple[str, ...], code: str
) -> None:
    refused(code, books, "saw", qty, serials(*numbers))


def test_issue_takes_a_serial_in_stock_once(books: dict[str, Any]) -> None:
    record(books, "saw", "2", serials("SN-1", "SN-2"))
    record(books, "saw", "-1", serials("SN-1"))
    sold = serial(books, "SN-1")
    assert (sold.status, sold.location) == (SerialStatus.ISSUED, None)
    with pytest.raises(TrackingConflict) as twice:
        record(books, "saw", "-1", serials("SN-1"))
    assert twice.value.error_list[0].code == "inventory.serial.not_in_stock"
    assert "was already issued" in str(twice.value.messages[0])
    with pytest.raises(TrackingConflict) as elsewhere:
        record(books, "saw", "-1", serials("SN-2"), where="store")
    assert elsewhere.value.error_list[0].code == "inventory.serial.other_location"
    refused("inventory.serial.not_in_stock", books, "saw", "-1", serials("SN-404"))
    refused("inventory.serial.in_stock", books, "saw", "1", serials("SN-2"), where="store")


def test_return_of_a_sold_serial_re_enters_stock(books: dict[str, Any]) -> None:
    record(books, "saw", "1", serials("SN-42"))
    record(books, "saw", "-1", serials("SN-42"))
    # A credit-note return is a negative issue (H-04-T10): quantity +1 of type issue.
    record(books, "saw", "1", serials("SN-42"), kind=MovementType.ISSUE, cost="410.00")
    back = serial(books, "SN-42")
    assert (back.status, back.location) == (SerialStatus.IN_STOCK, books["main"])
    record(books, "saw", "-1", serials("SN-42"))  # and can be sold again
    assert serial(books, "SN-42").status == SerialStatus.ISSUED


def test_negative_adjustment_scraps_the_serial(books: dict[str, Any]) -> None:
    record(books, "saw", "1", serials("SN-7"))
    record(books, "saw", "-1", serials("SN-7"), kind=MovementType.ADJUSTMENT)
    assert serial(books, "SN-7").status == SerialStatus.SCRAPPED


def test_transfer_moves_the_serial_and_its_reversal_moves_it_back(books: dict[str, Any]) -> None:
    record(books, "saw", "2", serials("SN-1", "SN-2"))
    moved = transfer(books, "saw", "1", serials("SN-2"))
    assert serial(books, "SN-2").location == books["store"]
    assert serial(books, "SN-1").location == books["main"]
    with org_context(books["org"]):
        # Both legs name the serial: the transfer-in took its transfer-out's tracking.
        assert StockMovementSerial.objects.filter(movement__in=moved).count() == 2
        MovementService.reverse(moved, date=DAY, reason="Sent by mistake", user=books["owner"])
    back = serial(books, "SN-2")
    assert (back.status, back.location) == (SerialStatus.IN_STOCK, books["main"])


def test_reversal_of_an_issue_puts_the_serial_back(books: dict[str, Any]) -> None:
    record(books, "saw", "1", serials("SN-5"))
    issue = record(books, "saw", "-1", serials("SN-5")).movements
    with org_context(books["org"]):
        MovementService.reverse(issue, date=DAY, reason="Wrong unit", user=books["owner"])
    assert serial(books, "SN-5").status == SerialStatus.IN_STOCK


# ---- batches -----------------------------------------------------------------------------------


def test_receipt_creates_batches_with_dates_and_levels(books: dict[str, Any]) -> None:
    done = record(
        books,
        "stain",
        "60",
        batches(("L-2311", "40", "2026-06-20", "2026-12-20"), ("L-2402", "20", None, "2027-03-01")),
    )
    lot = batch(books, "L-2311")
    assert (lot.mfg_date, lot.expiry_date) == (dt.date(2026, 6, 20), dt.date(2026, 12, 20))
    assert (level(books, "L-2311"), level(books, "L-2402")) == (D(40), D(20))
    with org_context(books["org"]):
        links = StockMovementBatch.objects.filter(movement=done.movements[0]).order_by("pk")
        assert [(lk.batch.number, lk.qty) for lk in links] == [("L-2311", 40), ("L-2402", 20)]
    record(books, "stain", "5", batches(("L-2311", "5", "2026-06-20", None)))  # same batch
    assert level(books, "L-2311") == D(45)
    refused(
        "inventory.batch.dates_differ",
        books,
        "stain",
        "1",
        batches(("L-2311", "1", None, "2027-01-01")),
    )
    refused(
        "inventory.batch.dates",
        books,
        "stain",
        "1",
        batches(("L-9", "1", "2027-01-02", "2027-01-01")),
    )


def test_issue_takes_from_batches_with_enough(books: dict[str, Any]) -> None:
    record(books, "stain", "10", batches(("L-1", "6"), ("L-2", "4")))
    done = record(books, "stain", "-8", batches(("L-1", "6"), ("L-2", "2")))
    assert (level(books, "L-1"), level(books, "L-2")) == (D(0), D(2))
    assert done.movements[0].batch_ref is None
    with pytest.raises(TrackingConflict) as short:
        record(books, "stain", "-3", batches(("L-2", "3")))
    assert short.value.error_list[0].code == "inventory.batch.insufficient"
    assert "2 at MAIN, 3 needed" in str(short.value.messages[0])
    refused("inventory.batch.unknown", books, "stain", "-1", batches(("L-404", "1")))
    refused("inventory.tracking.batch_qty", books, "stain", "-2", batches(("L-2", "1")))
    refused("inventory.tracking.batches_required", books, "stain", "5")
    refused("inventory.tracking.invalid", books, "stain", "1", serials("SN-1"))


def test_batch_transfer_moves_the_level(books: dict[str, Any]) -> None:
    record(books, "stain", "10", batches(("L-1", "10")))
    moved = transfer(books, "stain", "4", batches(("L-1", "4")))
    assert (level(books, "L-1"), level(books, "L-1", "store")) == (D(6), D(4))
    with org_context(books["org"]):
        MovementService.reverse(moved, date=DAY, reason="Back again", user=books["owner"])
    assert (level(books, "L-1"), level(books, "L-1", "store")) == (D(10), D(0))


def test_untracked_items_take_no_tracking(books: dict[str, Any]) -> None:
    refused("inventory.tracking.not_tracked", books, "chair", "1", serials("SN-1"))
    assert record(books, "chair", "1").movements[0].batch_ref is None


# ---- line tracking and stock documents ---------------------------------------------------------


def test_line_tracking_is_used_once_for_its_source_line(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        LineTracking(
            organisation=org,
            source_type="purchases.goods_receipt",
            source_line_id="PO-LINE-1",
            tracking=serials("SN-10", "SN-11").as_json(),
        ).save()
    record(
        books,
        "saw",
        "2",
        source_type="purchases.goods_receipt",
        source_line_id="PO-LINE-1",
    )
    assert serial(books, "SN-11").status == SerialStatus.IN_STOCK
    with org_context(org):
        assert not LineTracking.objects.exists()
    refused(
        "inventory.tracking.serials_required",
        books,
        "saw",
        "1",
        source_type="purchases.goods_receipt",
        source_line_id="PO-LINE-1",
    )


def test_tracking_parses_the_api_shape() -> None:
    parsed = Tracking.parse(
        {"batches": [{"number": " L-1 ", "qty": "2.5", "expiry_date": "2027-01-01"}]}
    )
    assert parsed is not None and parsed.batches[0].number == "L-1"
    assert parsed.as_json() == {
        "batches": [{"number": "L-1", "qty": "2.5", "mfg_date": None, "expiry_date": "2027-01-01"}]
    }
    assert Tracking.parse({}) is None and Tracking.parse({"serials": []}) is None
    for bad in ({"batches": [{"number": "L", "qty": "0"}]}, {"serials": [""]}, ["x"]):
        with pytest.raises(InventoryError):
            Tracking.parse(bad)


def test_stock_adjustment_carries_its_lines_tracking(books: dict[str, Any]) -> None:
    org = books["org"]
    ensure_reasons(org)
    with org_context(org):
        made = StockAdjustment(
            organisation=org,
            date=DAY,
            location=books["main"],
            reason=AdjustmentReason.objects.get(code="opening"),
        )
        made.save()
        StockAdjustmentLine(
            organisation=org,
            adjustment=made,
            item=books["saw"],
            quantity=D(2),
            unit_cost=D("410"),
            tracking=serials("SN-A", "SN-B").as_json(),
        ).save()
    posted = post_adjustment(made, books["owner"])
    assert serial(books, "SN-A").location == books["main"]
    reverse_document(posted, books["owner"], reason="Opening entered twice")
    assert serial(books, "SN-A").status != SerialStatus.IN_STOCK


def test_a_reissued_line_takes_the_reversed_movements_serials(books: dict[str, Any]) -> None:
    # An invoice revision reverses the old revision's movements, then issues the line again.
    record(books, "saw", "2", serials("SN-1", "SN-2"))
    first = record(
        books,
        "saw",
        "-1",
        serials("SN-2"),
        source_type="sales.invoice_revision",
        source_line_id="INV-LINE-1",
    ).movements
    with org_context(books["org"]):
        MovementService.reverse(first, date=DAY, reason="Invoice revised", user=books["owner"])
    assert serial(books, "SN-2").status == SerialStatus.IN_STOCK
    again = record(
        books, "saw", "-1", source_type="sales.invoice_revision", source_line_id="INV-LINE-1"
    )
    assert again.movements[0].serial_ref == "SN-2"
    assert serial(books, "SN-2").status == SerialStatus.ISSUED
    # A different quantity needs its serials chosen again.
    refused(
        "inventory.tracking.serials_required",
        books,
        "saw",
        "-2",
        source_type="sales.invoice_revision",
        source_line_id="INV-LINE-1",
    )
