"""H-08-T02 — ``BillOfMaterials`` (item, version, effective_from, status) and ``BomLine``
(component, qty in the component's base unit, scrap %).

Acceptance: the migration applies (row-level security on both tables); versions number 1, 2… per
item and are unique; two active versions of an item never share an effective date (drafts may);
a line's quantity is above zero, its scrap % in [0, 100); a component appears once per version;
the gross quantity per unit includes the scrap; lines go with their version."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction

from numo9.inventory.assembly_models import BillOfMaterials, BomLine, BomStatus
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
    books["set"] = tracked_item(org, "SET-5", name="Oak dining set")
    books["table"] = tracked_item(org, "TB-200", name="Oak table")
    return books


def bom(books: dict[str, Any], **fields: Any) -> BillOfMaterials:
    with org_context(books["org"]):
        made = BillOfMaterials(
            organisation=books["org"],
            item=fields.pop("item", books["set"]),
            effective_from=fields.pop("effective_from", DAY),
            **fields,
        )
        made.save()
        return made


def line(
    books: dict[str, Any], parent: BillOfMaterials, component: Any, qty: str, **kw: Any
) -> Any:
    with org_context(books["org"]):
        made = BomLine(organisation=books["org"], bom=parent, component=component, qty=D(qty), **kw)
        made.save()
        return made


@pytest.mark.parametrize("table", ["inventory_billofmaterials", "inventory_bomline"])
def test_tables_have_row_level_security(table: str) -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT relrowsecurity FROM pg_class WHERE relname = %s", [table])
        assert cursor.fetchone() == (True,)


def test_versions_number_per_item_and_are_unique(books: dict[str, Any]) -> None:
    first, second = bom(books), bom(books)
    other = bom(books, item=books["table"])
    assert (first.version, second.version, other.version) == (1, 2, 1)
    assert first.status == BomStatus.DRAFT and str(first) == "SET-5 v1"
    with transaction.atomic(), pytest.raises(IntegrityError):
        bom(books, version=1)


def test_active_versions_never_share_a_date(books: dict[str, Any]) -> None:
    bom(books, status=BomStatus.ACTIVE)
    bom(books)  # a draft on the same date is fine
    bom(books, status=BomStatus.ACTIVE, effective_from=DAY + dt.timedelta(days=1))
    with transaction.atomic(), pytest.raises(IntegrityError):
        bom(books, status=BomStatus.ACTIVE)
    with transaction.atomic(), pytest.raises(IntegrityError):
        bom(books, status="bogus")
    with transaction.atomic(), pytest.raises(IntegrityError):
        bom(books, labour_cost=D("-1"))


def test_line_quantity_scrap_and_uniqueness(books: dict[str, Any]) -> None:
    parent = bom(books)
    chairs = line(books, parent, books["chair"], "4")
    stain = line(books, parent, books["table"], "0.25", scrap_pct=D("2"), position=1)
    assert chairs.scrap_pct == 0 and chairs.gross_qty == D("4")
    assert stain.gross_qty == D("0.255")
    for qty, scrap in (("0", "0"), ("-1", "0"), ("1", "100"), ("1", "-0.01")):
        with transaction.atomic(), pytest.raises(IntegrityError):
            other = bom(books)
            line(books, other, books["chair"], qty, scrap_pct=D(scrap))
    with transaction.atomic(), pytest.raises(IntegrityError):
        line(books, parent, books["chair"], "1")  # once per version
    with org_context(books["org"]):
        assert [lv.component.code for lv in parent.lines.all()] == ["CH-100", "TB-200"]


def test_lines_go_with_their_version(books: dict[str, Any]) -> None:
    parent = bom(books)
    line(books, parent, books["chair"], "4")
    with org_context(books["org"]):
        parent.delete()
        assert not BomLine._base_manager.filter(organisation=books["org"]).exists()
