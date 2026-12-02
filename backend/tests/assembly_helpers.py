"""Books for the assembly tests (H-08): the stock books (H-04) with an assembled item SET-5 Oak
dining set and its components — TB-200 Oak table, CH-100 Oak dining chair, HW-12 Hardware kit,
GL-1 Wood glue — and stock received through the real MovementService."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.inventory.assemblies import BomLineInput, activate, create_bom
from numo9.inventory.assembly_models import BillOfMaterials
from numo9.inventory.models import MovementType
from numo9.inventory.movements import MovementLine, MovementService, Recorded
from numo9.tenancy.context import org_context
from tests.inventory_books import stock_books
from tests.inventory_helpers import tracked_item

D = Decimal
DAY = dt.date(2026, 11, 20)


def assembly_books(name: str = "Maple & Pine Supply Co.") -> dict[str, Any]:
    books = stock_books(name)
    org = books["org"]
    books["set"] = tracked_item(org, "SET-5", name="Oak dining set")
    books["table"] = tracked_item(org, "TB-200", name="Oak table")
    books["kit"] = tracked_item(org, "HW-12", name="Hardware kit")
    books["glue"] = tracked_item(org, "GL-1", name="Wood glue")
    return books


def receive(
    books: dict[str, Any],
    item: str,
    qty: str,
    cost: str,
    *,
    where: str = "main",
    day: dt.date = DAY - dt.timedelta(days=10),
    tracking: Any = None,
) -> Recorded:
    """A receipt of ``books[item]`` at ``cost`` (Dr Inventory / Cr GRNI)."""
    with org_context(books["org"]):
        return MovementService.record(
            [
                MovementLine(
                    books[item],
                    books[where],
                    D(qty),
                    MovementType.RECEIPT,
                    unit_cost=D(cost),
                    contra_account=books["grni"],
                    tracking=tracking,
                )
            ],
            date=day,
            source_type="tests.receipt",
            source_id="R",
            user=books["owner"],
        )


def dining_set_bom(books: dict[str, Any], **kw: Any) -> BillOfMaterials:
    """SET-5 = 1 TB-200 + 4 CH-100 + 1 HW-12 (5 % scrap) + 0.25 GL-1 (2 % scrap), active."""
    lines = kw.pop(
        "lines",
        [
            BomLineInput(books["table"], D("1")),
            BomLineInput(books["chair"], D("4")),
            BomLineInput(books["kit"], D("1"), D("5")),
            BomLineInput(books["glue"], D("0.25"), D("2")),
        ],
    )
    made = create_bom(
        books[kw.pop("item", "set")],
        effective_from=kw.pop("effective_from", dt.date(2026, 11, 1)),
        lines=lines,
        **kw,
    )
    return activate(made)


def stock_dining_set(books: dict[str, Any]) -> None:
    """9 tables @ 212.40, 26 chairs @ 57.95, 3 kits @ 3.10, 96 glue @ 11.20 at Main."""
    receive(books, "table", "9", "212.40")
    receive(books, "chair", "26", "57.95")
    receive(books, "kit", "3", "3.10")
    receive(books, "glue", "96", "11.20")
