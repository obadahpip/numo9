"""H-08-T03 — bill-of-materials rules: self-reference and cycles across bills (A → B → A
rejected, longer chains too, archived versions ignored, a diamond allowed), components tracked
and once each, quantities and scrap checked, labour needs its account; versioning (drafts only
are edited, activation, new version copies, one active version per date, the version in force
on a date)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.assemblies import (
    BomConflict,
    BomLineInput,
    activate,
    archive,
    bom_in_force,
    create_bom,
    delete_draft,
    find_cycle,
    new_version,
    update_bom,
)
from numo9.inventory.assembly_models import BillOfMaterials, BomStatus
from numo9.inventory.models import InventoryError
from numo9.items.models import Item, ItemType
from numo9.ledger.models import Account
from numo9.tenancy.context import org_context
from tests.inventory_books import stock_books
from tests.inventory_helpers import tracked_item

pytestmark = pytest.mark.django_db
D = Decimal
DAY = dt.date(2026, 11, 1)


@pytest.fixture
def books() -> dict[str, Any]:
    books = stock_books()
    org = books["org"]
    for key, code in (("a", "SET-5"), ("b", "TB-200"), ("c", "LEG-4"), ("d", "SCR-1")):
        books[key] = tracked_item(org, code, name=code)
    return books


def code_of(error: InventoryError) -> str:
    field, errors = next(iter(error.error_dict.items()))
    return str(errors[0].code)


def make(books: dict[str, Any], item: str, *parts: tuple[str, str], **kw: Any) -> BillOfMaterials:
    return create_bom(
        books[item],
        effective_from=kw.pop("effective_from", DAY),
        lines=[BomLineInput(books[key], D(qty)) for key, qty in parts],
        **kw,
    )


def test_self_reference_rejected(books: dict[str, Any]) -> None:
    with pytest.raises(InventoryError) as caught:
        make(books, "a", ("a", "1"))
    assert code_of(caught.value) == "inventory.bom.self_reference"
    assert "SET-5 can't be a component of its own bill" in str(caught.value.messages[0])


def test_a_b_a_rejected_with_the_path(books: dict[str, Any]) -> None:
    make(books, "a", ("b", "1"), ("chair", "4"))
    with pytest.raises(InventoryError) as caught:
        make(books, "b", ("a", "1"))
    assert code_of(caught.value) == "inventory.bom.cycle"
    assert "(TB-200 → SET-5 → TB-200)" in str(caught.value.messages[0])


def test_longer_cycle_rejected_and_diamond_allowed(books: dict[str, Any]) -> None:
    make(books, "a", ("b", "1"), ("c", "4"))
    make(books, "b", ("d", "8"))
    make(books, "c", ("d", "2"))  # a diamond: A → B → D and A → C → D is no cycle
    with pytest.raises(InventoryError) as caught:
        make(books, "d", ("a", "1"))
    assert code_of(caught.value) == "inventory.bom.cycle"
    message = str(caught.value.messages[0])
    assert "(SCR-1 → SET-5 → TB-200 → SCR-1)" in message
    with org_context(books["org"]):
        assert find_cycle(books["org"], books["d"], [books["chair"].pk]) is None
        path = find_cycle(books["org"], books["d"], [books["a"].pk])
    assert path is not None and path[0] == path[-1] == books["d"].pk and len(path) == 4


def test_cycle_checked_when_editing_and_archived_versions_ignored(books: dict[str, Any]) -> None:
    first = make(books, "a", ("b", "1"))
    other = make(books, "b", ("chair", "2"))
    with pytest.raises(InventoryError):
        update_bom(other, lines=[BomLineInput(books["a"], D("1"))])
    archive(first)  # archived versions leave the graph
    update_bom(other, lines=[BomLineInput(books["a"], D("1"))])
    with org_context(books["org"]):
        assert [row.component_id for row in other.lines.all()] == [books["a"].pk]


def test_components_tracked_once_with_valid_quantities(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        service = Item(organisation=org, code="SRV", name="Assembly labour", type=ItemType.SERVICE)
        service.save()
    cases = [
        ([BomLineInput(service, D("1"))], "inventory.bom.not_tracked"),
        (
            [BomLineInput(books["b"], D("1")), BomLineInput(books["b"], D("2"))],
            "inventory.bom.duplicate",
        ),
        ([BomLineInput(books["b"], D("0"))], "inventory.bom.qty"),
        ([BomLineInput(books["b"], D("0.0000001"))], "inventory.bom.qty"),
        ([BomLineInput(books["b"], "x")], "inventory.bom.number"),
        ([BomLineInput(books["b"], D("1"), D("100"))], "inventory.bom.scrap"),
        ([BomLineInput(books["b"], D("1"), D("-1"))], "inventory.bom.scrap"),
    ]
    for lines, code in cases:
        with pytest.raises(InventoryError) as caught:
            create_bom(books["a"], effective_from=DAY, lines=lines)
        assert code_of(caught.value) == code, lines
    with pytest.raises(InventoryError) as caught:
        create_bom(service, effective_from=DAY, lines=[])
    assert code_of(caught.value) == "inventory.bom.not_tracked"
    made = create_bom(
        books["a"], effective_from=DAY, lines=[BomLineInput(books["b"], "0.25", "2.5")]
    )
    with org_context(org):
        row = made.lines.get()
    assert (row.qty, row.scrap_pct) == (D("0.25"), D("2.5"))


def test_labour_needs_its_account(books: dict[str, Any]) -> None:
    with pytest.raises(InventoryError) as caught:
        make(books, "a", ("b", "1"), labour_cost=D("25"))
    assert code_of(caught.value) == "inventory.bom.account"
    with org_context(books["org"]):
        account = Account.objects.filter(code="5000").first() or books["cogs"]
    made = make(books, "a", ("b", "1"), labour_cost="25", absorption_account=account)
    assert made.labour_cost == D("25") and made.absorption_account_id == account.pk


def test_versioning_drafts_only_edited(books: dict[str, Any]) -> None:
    first = make(books, "a", ("b", "1"), ("chair", "4"))
    with pytest.raises(InventoryError) as caught:
        activate(make(books, "a"))
    assert code_of(caught.value) == "inventory.bom.empty"
    live = activate(first)
    assert live.status == BomStatus.ACTIVE
    with pytest.raises(BomConflict) as conflict:
        update_bom(live, notes="changed")
    assert conflict.value.error_list[0].code == "inventory.bom.not_draft"
    with pytest.raises(BomConflict):
        delete_draft(live)
    copy = new_version(live, effective_from=DAY + dt.timedelta(days=30))
    assert copy.status == BomStatus.DRAFT and copy.version == 3
    with org_context(books["org"]):
        assert [(r.component.code, r.qty) for r in copy.lines.all()] == [
            ("TB-200", D("1")),
            ("CH-100", D("4")),
        ]
    same_day = new_version(live)
    with pytest.raises(BomConflict) as conflict:
        activate(same_day)
    assert conflict.value.error_list[0].code == "inventory.bom.date_taken"
    delete_draft(same_day)
    update_bom(copy, lines=[BomLineInput(books["b"], D("1")), BomLineInput(books["c"], D("4"))])
    activate(copy)
    assert bom_in_force(books["a"], DAY - dt.timedelta(days=1)) is None
    assert bom_in_force(books["a"], DAY + dt.timedelta(days=29)) == live
    assert bom_in_force(books["a"], DAY + dt.timedelta(days=30)) == copy
    archive(copy)
    assert bom_in_force(books["a"], DAY + dt.timedelta(days=60)) == live
    with pytest.raises(BomConflict):
        archive(copy)
