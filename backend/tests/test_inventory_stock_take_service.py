"""H-07-T10 — stock-take service: start (snapshot), count, submit, approve → adjustment with reason
"count"; segregation of duties.

Main holds 14 chairs, batch L-1 of wood stain (8) and saws SN-1, SN-2; Montréal holds 3 chairs.
The count starts (snapshot of Main only), 2 chairs are sold during the count, then the counter
finds 11 chairs, 10 of L-1, SN-1 but not SN-2, and 3 of a batch L-NEW that wasn't in the system.

Acceptance: approve posts the variance adjustment (chairs −1 = 11 − (14 − 2), L-1 +2, SN-2 −1, L-NEW
+3) with reason "count" and its journal; on hand matches the count; the counter can't approve when
separate approver is on (403), can when it's off; uncounted lines block submission unless counted
as zero; wrong-status steps are refused; a count without variances approves with no adjustment."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.accounts.models import User
from numo9.inventory import stocktake as service
from numo9.inventory.models import (
    BatchLevel,
    InventoryError,
    SerialNumber,
    StockLevel,
    StockMovement,
    StockTakeLine,
    TrackingSettings,
)
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.inventory_books import balance
from tests.tracking_helpers import batches, record, serials, tracking_books

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    books = tracking_books()
    counter = User.objects.create_user("sam.counter@maple.ca", name="Sam Counter")
    OrganisationMember.objects.create(organisation=books["org"], user=counter, role="admin")
    books["counter"] = counter
    record(books, "chair", "14", cost="5.00")
    record(books, "chair", "3", cost="5.00", where="store")
    record(books, "stain", "8", batches(("L-1", "8")), cost="7.80")
    record(books, "saw", "2", serials("SN-1", "SN-2"), cost="120.00")
    return books


def lines(take: Any) -> dict[str, StockTakeLine]:
    with org_context(take.organisation):
        found = take.lines.select_related("item", "batch", "serial")
        return {
            ln.item.code
            + (f"/{ln.batch.number}" if ln.batch else "")
            + (f"/{ln.serial.number}" if ln.serial else ""): ln
            for ln in found
        }


def started(books: dict[str, Any]) -> Any:
    take = service.create(books["org"], books["main"], books["owner"])
    return service.start(take, books["owner"])


def counted(books: dict[str, Any]) -> Any:
    take = started(books)
    record(books, "chair", "-2")  # sold during the count
    found = lines(take)
    service.count(
        take,
        books["counter"],
        [
            (found["CH-100"], "11"),
            (found["PT-500/L-1"], "10"),
            (found["SAW-9/SN-1"], "1"),
            (found["SAW-9/SN-2"], "0"),
        ],
    )
    service.add_line(take, books["counter"], books["stain"], "3", batch="L-NEW")
    return service.submit(take, books["counter"])


def test_start_snapshots_the_location(books: dict[str, Any]) -> None:
    take = started(books)
    assert (take.status, take.number, take.started_by) == ("counting", "ST-0001", books["owner"])
    found = lines(take)
    assert {k: v.snapshot_qty for k, v in found.items()} == {
        "CH-100": D(14),
        "PT-500/L-1": D(8),
        "SAW-9/SN-1": D(1),
        "SAW-9/SN-2": D(1),
    }
    assert all(ln.counted_qty is None for ln in found.values())
    second = service.start(service.create(books["org"], books["store"]), books["owner"])
    assert second.number == "ST-0002" and set(lines(second)) == {"CH-100"}


def test_submit_computes_moved_expected_and_variance(books: dict[str, Any]) -> None:
    take = counted(books)
    assert take.status == "submitted" and take.submitted_by == books["counter"]
    found = lines(take)
    assert (found["CH-100"].moved_qty, found["CH-100"].expected_qty) == (D(-2), D(12))
    assert {k: v.variance for k, v in found.items()} == {
        "CH-100": D(-1),
        "PT-500/L-1": D(2),
        "SAW-9/SN-1": D(0),
        "SAW-9/SN-2": D(-1),
        "PT-500/L-NEW": D(3),
    }


def test_approve_posts_the_count_adjustment(books: dict[str, Any]) -> None:
    take = counted(books)
    approved = service.approve(take, books["owner"])
    assert approved.status == "approved" and approved.approved_by == books["owner"]
    adjustment = approved.adjustment
    assert adjustment is not None and adjustment.status == "posted"
    assert adjustment.reason is not None and adjustment.reason.code == "count"
    assert adjustment.reference == "ST-0001"
    org = books["org"]
    with org_context(org):
        moved = list(
            StockMovement.objects.filter(source_id=str(adjustment.public_id))
            .order_by("pk")
            .values_list("item__code", "base_qty")
        )
        assert sorted(moved) == sorted(
            [("CH-100", D(-1)), ("PT-500", D(2)), ("SAW-9", D(-1)), ("PT-500", D(3))]
        )
        assert StockLevel.objects.get(item=books["chair"], location=books["main"]).qty_on_hand == 11
        level = BatchLevel.objects.get(batch__number="L-1", location=books["main"])
        assert level.qty == 10
        assert BatchLevel.objects.get(batch__number="L-NEW").qty == 3
        assert SerialNumber.objects.get(number="SN-2").status == "scrapped"
        assert adjustment.journal_entry is not None
    # Chair −1 @ 5.00, L-1 +2 and L-NEW +3 at the stain's average 7.80, SN-2 −1 @ 120.00.
    assert balance(books["inventory"], adjustment.journal_entry) == D("-86.00")


def test_counter_cannot_approve_when_separate_approver_is_on(books: dict[str, Any]) -> None:
    take = counted(books)
    with pytest.raises(service.StockTakeRefused) as error:
        service.approve(take, books["counter"])
    assert error.value.status_code == 403
    assert error.value.error_list[0].code == "inventory.stocktake.same_person"
    with org_context(books["org"]):
        TrackingSettings(organisation=books["org"], stock_take_separate_approver=False).save()
    assert service.approve(take, books["counter"]).status == "approved"


def test_uncounted_lines_block_submission_unless_zero(books: dict[str, Any]) -> None:
    take = started(books)
    found = lines(take)
    service.count(take, books["counter"], [(found["CH-100"], "14")])
    with pytest.raises(service.StockTakeRefused) as error:
        service.submit(take, books["counter"])
    assert error.value.error_list[0].code == "inventory.stocktake.uncounted"
    assert "3 lines" in error.value.error_list[0].messages[0]
    take = service.submit(take, books["counter"], zero_uncounted=True)
    assert lines(take)["PT-500/L-1"].variance == D(-8)
    reopened = service.reopen(take, books["owner"])
    assert reopened.status == "counting" and reopened.submitted_by is None


def test_wrong_status_and_bad_counts_are_refused(books: dict[str, Any]) -> None:
    draft = service.create(books["org"], books["main"], books["owner"])
    with pytest.raises(service.StockTakeRefused) as error:
        service.submit(draft, books["owner"])
    assert error.value.error_list[0].code == "inventory.stocktake.status"
    take = service.start(draft, books["owner"])
    with pytest.raises(InventoryError) as bad:
        service.count(take, books["owner"], [(lines(take)["CH-100"], "-1")])
    assert bad.value.error_dict["counted_qty"][0].code == "inventory.stocktake.quantity"
    with pytest.raises(InventoryError) as unknown:
        service.add_line(take, books["owner"], books["saw"], "1", serial="SN-404")
    assert unknown.value.error_dict["serial"][0].code == "inventory.stocktake.serial_unknown"
    with pytest.raises(InventoryError) as duplicate:
        service.add_line(take, books["owner"], books["chair"], "1")
    assert duplicate.value.error_dict["item"][0].code == "inventory.stocktake.duplicate"
    assert service.cancel(take, books["owner"]).status == "cancelled"
    with pytest.raises(service.StockTakeRefused):
        service.start(take, books["owner"])


def test_count_without_variances_posts_nothing(books: dict[str, Any]) -> None:
    take = started(books)
    service.count(take, books["counter"], [(ln, ln.snapshot_qty) for ln in lines(take).values()])
    take = service.submit(take, books["counter"])
    approved = service.approve(take, books["owner"])
    assert approved.status == "approved" and approved.adjustment is None
