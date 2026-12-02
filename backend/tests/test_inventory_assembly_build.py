"""H-08-T05 — assembly builds: build 10 consumes per BOM and the finished goods go +10 at
Σ component cost + labour, in one transaction; journals keep GL inventory = valuation (one
inventory account: only the labour posts; separate accounts: Dr finished / Cr component); a short
component blocks the build (409, nothing moves, no number used) unless back-ordering is allowed;
batch / serial components issue their picks (batches FEFO by default), a tracked assembly names
its new batch; lock dates; drafts follow the bill in force and the quantity; the rounding
revaluation for very large quantities."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.assemblies import BomLineInput
from numo9.inventory.assembly_builds import BuildShortage, draft_build, post_build, update_build
from numo9.inventory.assembly_models import AssemblyBuild
from numo9.inventory.models import (
    InventoryError,
    MovementType,
    StockDocumentStatus,
    StockLevel,
    StockMovement,
)
from numo9.inventory.tieout import tieout
from numo9.items.models import Item
from numo9.ledger.models import Account, AccountSubtype, AccountType
from numo9.orgsettings.locks import LockedPeriod
from numo9.orgsettings.models import LockDate
from numo9.tenancy.context import org_context
from tests.assembly_helpers import DAY, assembly_books, dining_set_bom, receive
from tests.inventory_books import balance
from tests.inventory_helpers import tracked_item
from tests.tracking_helpers import batches, serials, with_mode

pytestmark = pytest.mark.django_db
D = Decimal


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


def on_hand(books: dict[str, Any], key: str, where: str = "main") -> Decimal:
    with org_context(books["org"]):
        level = StockLevel.objects.filter(item=books[key], location=books[where]).first()
        return Decimal(level.qty_on_hand) if level else D(0)


def tied(books: dict[str, Any]) -> None:
    rows = tieout(books["org"])
    assert [(str(r.account), r.difference) for r in rows if r.difference] == []


def build(books: dict[str, Any], qty: str = "10", **kw: Any) -> AssemblyBuild:
    with org_context(books["org"]):
        return draft_build(
            books[kw.pop("item", "set")],
            quantity=D(qty),
            location=books[kw.pop("where", "main")],
            date=kw.pop("date", DAY),
            **kw,
        )


def test_build_ten_consumes_per_bom_and_finished_plus_ten(books: dict[str, Any]) -> None:
    dining_set_bom(books, labour_cost=D("25"), absorption_account=books["labour"])
    draft = build(books)
    assert draft.labour_amount == D("250.00") and draft.absorption_account == books["labour"]
    with org_context(books["org"]):
        assert [(ln.component.code, ln.needed_qty) for ln in draft.lines.all()] == [
            ("TB-200", D("10")),
            ("CH-100", D("40")),
            ("HW-12", D("10.5")),
            ("GL-1", D("2.55")),
        ]
    posted = post_build(draft, books["owner"])
    assert posted.number == "BLD-0001" and posted.status == StockDocumentStatus.POSTED
    assert (on_hand(books, "table"), on_hand(books, "chair")) == (D(2), D(10))
    assert (on_hand(books, "kit"), on_hand(books, "glue")) == (D("9.5"), D("93.45"))
    assert on_hand(books, "set") == D(10)
    assert (posted.components_cost, posted.total_cost, posted.unit_cost) == (
        D("4503.11"),
        D("4753.11"),
        D("475.311"),
    )
    with org_context(books["org"]):
        movements = list(
            StockMovement.objects.filter(source_id=str(posted.public_id)).order_by("pk")
        )
        assert [(m.type, m.item.code, m.base_qty, m.total_cost) for m in movements] == [
            (MovementType.ASSEMBLY_ISSUE, "TB-200", D("-10"), D("-2124.00")),
            (MovementType.ASSEMBLY_ISSUE, "CH-100", D("-40"), D("-2318.00")),
            (MovementType.ASSEMBLY_ISSUE, "HW-12", D("-10.5"), D("-32.55")),
            (MovementType.ASSEMBLY_ISSUE, "GL-1", D("-2.55"), D("-28.56")),
            (MovementType.ASSEMBLY_RECEIPT, "SET-5", D("10"), D("4753.11")),
        ]
        assert [ln.total_cost for ln in posted.lines.all()] == [
            D("2124.00"),
            D("2318.00"),
            D("32.55"),
            D("28.56"),
        ]
    # One inventory account: components and finished goods net to zero; only labour posts.
    assert posted.journal_entry is None and posted.labour_entry is not None
    assert balance(books["inventory"], posted.labour_entry) == D("250.00")
    assert balance(books["labour"], posted.labour_entry) == D("-250.00")
    assert movements[-1].journal_entry_id == posted.labour_entry.pk
    tied(books)


def test_separate_inventory_accounts_post_finished_against_components(
    books: dict[str, Any],
) -> None:
    org = books["org"]
    with org_context(org):
        finished = Account(
            organisation=org,
            code="1410",
            name_i18n={"en-ca": "Finished goods"},
            type=AccountType.ASSET,
            subtype=AccountSubtype.INVENTORY,
        )
        finished.save()
        Item._base_manager.filter(pk=books["set"].pk).update(inventory_account=finished)
        books["set"] = Item.objects.get(pk=books["set"].pk)
    dining_set_bom(books)
    posted = post_build(build(books, "1"), books["owner"])
    assert posted.labour_entry is None and posted.journal_entry is not None
    assert balance(finished, posted.journal_entry) == D("450.32")
    assert balance(books["inventory"], posted.journal_entry) == D("-450.32")
    tied(books)


def test_short_component_blocks_and_nothing_moves(books: dict[str, Any]) -> None:
    dining_set_bom(books)
    draft = build(books, "13")
    with pytest.raises(BuildShortage) as caught:
        post_build(draft, books["owner"])
    error = caught.value
    assert error.status_code == 409 and error.error_list[0].code == "inventory.build.insufficient"
    assert [(s.component.code, s.on_hand, s.needed) for s in error.shortages] == [
        ("TB-200", D("12"), D("13")),
        ("CH-100", D("50"), D("52")),
    ]
    assert "SKU" not in str(error.messages[0]) and "TB-200: 12 on hand, 13 needed" in str(
        error.messages[0]
    )
    with org_context(books["org"]):
        draft.refresh_from_db()
        assert draft.status == StockDocumentStatus.DRAFT and draft.number == ""
        assert not StockMovement.objects.filter(source_id=str(draft.public_id)).exists()
    assert on_hand(books, "set") == 0
    # Back-ordering allowed for the short components: the build goes through.
    with org_context(books["org"]):
        Item._base_manager.filter(pk__in=[books["table"].pk, books["chair"].pk]).update(
            allow_backorder=True
        )
    posted = post_build(draft, books["owner"])
    assert posted.number == "BLD-0001"
    assert (on_hand(books, "table"), on_hand(books, "chair")) == (D(-1), D(-2))
    assert on_hand(books, "set") == D(13)
    tied(books)


def test_tracked_components_and_tracked_assembly(books: dict[str, Any]) -> None:
    org = books["org"]
    books["glue"] = with_mode(tracked_item(org, "GL-2", name="Batch glue"), "batch")
    books["kit"] = with_mode(tracked_item(org, "HW-SN", name="Serial kit"), "serial")
    books["set"] = with_mode(tracked_item(org, "SET-T", name="Tracked set"), "batch")
    receive(books, "glue", "4", "11.20", tracking=batches(("G-1", "4", None, "2027-01-31")))
    receive(books, "glue", "10", "11.20", tracking=batches(("G-2", "10", None, "2026-12-31")))
    receive(books, "kit", "3", "3.10", tracking=serials("K-1", "K-2", "K-3"))
    dining_set_bom(
        books,
        lines=[
            BomLineInput(books["chair"], D("4")),
            BomLineInput(books["kit"], D("1")),
            BomLineInput(books["glue"], D("0.25"), D("2")),
        ],
    )
    draft = build(books, "2")
    with pytest.raises(InventoryError):  # the serial kit needs its serial numbers
        post_build(draft, books["owner"])
    kit_id = books["kit"].pk
    update_build(
        draft,
        tracking={"batches": [{"number": "SET-B1", "qty": "2"}]},
        component_tracking={kit_id: {"serials": ["K-1", "K-3"]}},
    )
    posted = post_build(draft, books["owner"])
    with org_context(books["org"]):
        lines = {ln.component.code: ln for ln in posted.lines.all()}
        glue = StockMovement.objects.get(
            source_id=str(posted.public_id), item=books["glue"], type=MovementType.ASSEMBLY_ISSUE
        )
        receipt = StockMovement.objects.get(
            source_id=str(posted.public_id), type=MovementType.ASSEMBLY_RECEIPT
        )
    assert lines["HW-SN"].tracking == {"serials": ["K-1", "K-3"]}
    assert glue.batch_ref == "G-2"  # first expiry first out
    assert receipt.batch_ref == "SET-B1"
    tied(books)


def test_lock_date_rolls_back(books: dict[str, Any]) -> None:
    dining_set_bom(books)
    draft = build(books, "1")
    with org_context(books["org"]):
        LockDate(organisation=books["org"], module="gl", level="everyone", date=DAY).save()
    with pytest.raises(LockedPeriod):
        post_build(draft, books["owner"])
    assert (on_hand(books, "table"), on_hand(books, "set")) == (D(12), D(0))


def test_drafts_follow_the_bill_and_quantity(books: dict[str, Any]) -> None:
    with pytest.raises(InventoryError) as caught:
        build(books)
    assert caught.value.error_dict["bom"][0].code == "inventory.build.no_bom"
    first = dining_set_bom(books)
    later = dining_set_bom(
        books,
        effective_from=DAY + dt.timedelta(days=5),
        lines=[BomLineInput(books["table"], D("1")), BomLineInput(books["chair"], D("6"))],
    )
    assert build(books, "1").bom == first
    draft = build(books, "1", date=DAY + dt.timedelta(days=5))
    assert draft.bom == later
    update_build(draft, quantity=D("3"))
    with org_context(books["org"]):
        assert [ln.needed_qty for ln in draft.lines.all()] == [D("3"), D("18")]
    with pytest.raises(InventoryError):
        build(books, "0")
    with pytest.raises(InventoryError):
        build(books, "1.00001")  # beyond the item's 4 decimals
    with pytest.raises(InventoryError):
        post_build(build(books, "1", labour_amount=D("10")))  # no absorption account
    posted = post_build(draft, books["owner"])
    with pytest.raises(InventoryError) as again:
        post_build(posted, books["owner"])
    assert again.value.error_list[0].code == "inventory.document.not_draft"
    with pytest.raises(InventoryError):
        update_build(posted, quantity=D("1"))


def test_very_large_quantity_keeps_the_exact_value(books: dict[str, Any]) -> None:
    dining_set_bom(books, lines=[BomLineInput(books["kit"], D("0.0001"))])
    # 30,000 sets: 3 kits at 3.10 + 1.00 labour = 10.30; no 6-decimal unit cost gives 10.30
    # (0.000343 × 30,000 = 10.29), so a revaluation of the receipt carries the cent.
    draft = build(books, "30000", labour_amount=D("1.00"), absorption_account=books["labour"])
    posted = post_build(draft, books["owner"])
    assert posted.total_cost == D("10.30")
    with org_context(books["org"]):
        rows = StockMovement.objects.filter(source_id=str(posted.public_id), item=books["set"])
        assert sorted((m.type, m.total_cost) for m in rows) == [
            (MovementType.ASSEMBLY_RECEIPT, D("10.29")),
            (MovementType.REVALUATION, D("0.01")),
        ]
    tied(books)
