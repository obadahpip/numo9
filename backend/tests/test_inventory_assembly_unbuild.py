"""H-08-T06 — unbuild: reversing a posted build restores the components at their issued cost,
takes the finished goods out and reverses the build's journals (GL inventory = valuation); the
build becomes Reversed with the reason and date; a reason is required, a build is unbuilt once,
drafts can't be; finished goods no longer on hand refuse it (409, nothing changes); serial
components come back to stock; lock dates apply."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.assemblies import BomLineInput
from numo9.inventory.assembly_builds import draft_build, post_build, unbuild
from numo9.inventory.assembly_models import AssemblyBuild
from numo9.inventory.models import (
    InventoryError,
    MovementType,
    SerialNumber,
    SerialStatus,
    StockDocumentStatus,
    StockLevel,
    StockMovement,
)
from numo9.inventory.stock import InsufficientStock
from numo9.inventory.tieout import tieout
from numo9.ledger.models import Account
from numo9.orgsettings.locks import LockedPeriod
from numo9.orgsettings.models import LockDate
from numo9.tenancy.context import org_context
from tests.assembly_helpers import DAY, assembly_books, dining_set_bom, receive
from tests.inventory_books import balance
from tests.inventory_helpers import tracked_item
from tests.tracking_helpers import serials, with_mode

pytestmark = pytest.mark.django_db
D = Decimal
LATER = DAY + dt.timedelta(days=3)


@pytest.fixture
def books() -> dict[str, Any]:
    books = assembly_books()
    receive(books, "table", "12", "212.40")
    receive(books, "chair", "50", "57.95")
    receive(books, "kit", "20", "3.10")
    receive(books, "glue", "96", "11.20")
    with org_context(books["org"]):
        books["labour"] = Account.objects.filter(code="5000").first() or books["cogs"]
    return books


def on_hand(books: dict[str, Any], key: str) -> Decimal:
    with org_context(books["org"]):
        level = StockLevel.objects.filter(item=books[key], location=books["main"]).first()
        return Decimal(level.qty_on_hand) if level else D(0)


def posted_build(books: dict[str, Any], qty: str = "10") -> AssemblyBuild:
    with org_context(books["org"]):
        draft = draft_build(books["set"], quantity=D(qty), location=books["main"], date=DAY)
    return post_build(draft, books["owner"])


def test_unbuild_restores_components(books: dict[str, Any]) -> None:
    dining_set_bom(books, labour_cost=D("25"), absorption_account=books["labour"])
    before = {k: on_hand(books, k) for k in ("table", "chair", "kit", "glue")}
    done = posted_build(books)
    assert on_hand(books, "set") == D(10)
    reversed_build = unbuild(done, books["owner"], reason="Built with the wrong finish", date=LATER)
    assert {k: on_hand(books, k) for k in before} == before
    assert on_hand(books, "set") == D(0)
    assert reversed_build.status == StockDocumentStatus.REVERSED
    assert reversed_build.reversal_reason == "Built with the wrong finish"
    assert reversed_build.reversal_date == LATER and reversed_build.reversed_by == books["owner"]
    with org_context(books["org"]):
        rows = list(StockMovement.objects.filter(source_id=str(done.public_id)).order_by("pk"))
        reversals = [m for m in rows if m.reversal_of_id is not None]
        assert len(reversals) == 5 and all(m.date == LATER for m in reversals)
        assert {
            (m.item.code, m.base_qty, m.total_cost)
            for m in reversals
            if m.type == MovementType.ASSEMBLY_ISSUE
        } == {
            ("TB-200", D("10"), D("2124.00")),
            ("CH-100", D("40"), D("2318.00")),
            ("HW-12", D("10.5"), D("32.55")),
            ("GL-1", D("2.55"), D("28.56")),
        }
        assert sum((m.total_cost for m in rows), D(0)) == 0
    assert balance(books["labour"]) == 0  # the labour journal is reversed
    assert [r.difference for r in tieout(books["org"]) if r.difference] == []


def test_reason_required_once_and_posted_only(books: dict[str, Any]) -> None:
    dining_set_bom(books)
    with org_context(books["org"]):
        draft = draft_build(books["set"], quantity=D("1"), location=books["main"], date=DAY)
    with pytest.raises(InventoryError) as caught:
        unbuild(draft, books["owner"], reason="Mistake")
    assert caught.value.error_list[0].code == "inventory.document.not_reversible"
    done = post_build(draft, books["owner"])
    with pytest.raises(InventoryError):
        unbuild(done, books["owner"], reason=" ")
    unbuild(done, books["owner"], reason="Mistake")
    with pytest.raises(InventoryError):
        unbuild(done, books["owner"], reason="Again")


def test_finished_goods_gone_refuse(books: dict[str, Any]) -> None:
    dining_set_bom(books)
    done = posted_build(books, "2")
    with org_context(books["org"]):
        from numo9.inventory.movements import MovementLine, MovementService

        MovementService.record(
            [
                MovementLine(
                    books["set"],
                    books["main"],
                    D("-1"),
                    MovementType.ISSUE,
                    contra_account=books["cogs"],
                )
            ],
            date=DAY,
            source_type="tests.sale",
            source_id="S",
            user=books["owner"],
        )
    with pytest.raises(InsufficientStock):
        unbuild(done, books["owner"], reason="Mistake")
    with org_context(books["org"]):
        done.refresh_from_db()
    assert done.status == StockDocumentStatus.POSTED
    assert (on_hand(books, "set"), on_hand(books, "table")) == (D(1), D(10))


def test_serial_components_return_to_stock(books: dict[str, Any]) -> None:
    books["sn"] = with_mode(tracked_item(books["org"], "HW-SN", name="Serial kit"), "serial")
    receive(books, "sn", "2", "3.10", tracking=serials("K-1", "K-2"))
    dining_set_bom(
        books,
        lines=[BomLineInput(books["chair"], D("4")), BomLineInput(books["sn"], D("1"))],
    )
    with org_context(books["org"]):
        draft = draft_build(
            books["set"],
            quantity=D("1"),
            location=books["main"],
            date=DAY,
            component_tracking={books["sn"].pk: {"serials": ["K-2"]}},
        )
    done = post_build(draft, books["owner"])
    with org_context(books["org"]):
        assert SerialNumber.objects.get(number="K-2").status == SerialStatus.ISSUED
    unbuild(done, books["owner"], reason="Mistake")
    with org_context(books["org"]):
        k2 = SerialNumber.objects.get(number="K-2")
        assert k2.status == SerialStatus.IN_STOCK and k2.location_id == books["main"].pk


def test_lock_date_applies(books: dict[str, Any]) -> None:
    dining_set_bom(books)
    done = posted_build(books, "1")
    with org_context(books["org"]):
        LockDate(organisation=books["org"], module="gl", level="everyone", date=DAY).save()
    with pytest.raises(LockedPeriod):
        unbuild(done, books["owner"], reason="Mistake")
    unbuild(done, books["owner"], reason="Mistake", date=LATER)
    assert on_hand(books, "set") == 0
