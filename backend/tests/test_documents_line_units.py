"""H-02-T07 — unit fields on document lines: ``entered_unit``, ``entered_qty`` (the line's
``quantity``), ``base_qty`` (computed), ``unit_price_per_entered_unit`` (the line's
``unit_price``), ``base_unit_price`` and the rounding residual — on every sales and purchase line
model (stock lines arrive with H-04).

Acceptance: lines store both quantities — the migration gives lines saved before units their
item's base unit and base quantity; the entered quantity and unit are kept as typed.
"""

from __future__ import annotations

from decimal import Decimal
from importlib import import_module
from typing import Any

import pytest
from django.apps import apps

from numo9.items.models import Item, Unit
from numo9.purchases.models import (
    BillLine,
    PurchaseOrderLine,
    RecurringBillLine,
    SupplierCreditLine,
)
from numo9.sales.models import CreditNoteLine, InvoiceLine, QuoteLine, RecurringInvoiceLine
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill, bill_books
from tests.sales_helpers import draft, sales_books

pytestmark = pytest.mark.django_db

LINE_MODELS = (
    InvoiceLine,
    CreditNoteLine,
    QuoteLine,
    RecurringInvoiceLine,
    PurchaseOrderLine,
    BillLine,
    SupplierCreditLine,
    RecurringBillLine,
)


@pytest.mark.parametrize("model", LINE_MODELS, ids=lambda m: m.__name__)
def test_every_line_model_has_the_unit_fields(model: Any) -> None:
    names = {f.name for f in model._meta.get_fields()}
    assert {"entered_unit", "base_qty", "base_qty_residual", "base_unit_price"} <= names
    field = model._meta.get_field("base_qty")
    assert (field.max_digits, field.decimal_places, field.null) == (18, 6, True)
    line = model(quantity=Decimal("2"), unit_price=Decimal("60"))
    assert line.entered_qty == Decimal("2")
    assert line.unit_price_per_entered_unit == Decimal("60")
    line.entered_qty = Decimal("3")
    line.unit_price_per_entered_unit = Decimal("55")
    assert (line.quantity, line.unit_price) == (Decimal("3"), Decimal("55"))


def _item(org: Any, code: str) -> Item:
    with org_context(org):
        item = Item(organisation=org, code=code, name=f"Item {code}")
        item.save()
        return item


def test_the_migration_puts_existing_sales_lines_in_base_units() -> None:
    books = sales_books()
    org = books["org"]
    chair = _item(org, "CH-100")
    invoice = draft(
        books, [("3", "60.00", "sales.ON.standard"), ("1", "10.00", "sales.ON.standard")]
    )
    with org_context(org):
        first, second = invoice.lines.order_by("position")
        first.item = chair
        first.save()
        # As before the migration: no unit and no base quantity on either line.
        InvoiceLine._base_manager.filter(document=invoice).update(
            entered_unit=None, base_qty=None, base_unit_price=None
        )
    import_module("numo9.sales.migrations.0026_line_units").existing_lines_in_base_units(apps, None)
    with org_context(org):
        first, second = invoice.lines.order_by("position")
        each = Unit.objects.get(code="ea")
    assert first.entered_unit_id == each.pk
    assert (first.entered_qty, first.base_qty) == (Decimal("3"), Decimal("3"))
    assert first.base_unit_price == Decimal("60")
    # A line without an item has no base quantity.
    assert (second.entered_unit_id, second.base_qty) == (None, None)


def test_the_migration_puts_existing_purchase_lines_in_base_units() -> None:
    books = bill_books()
    org = books["org"]
    tiles = _item(org, "TL-1")
    with org_context(org):
        box = Unit.objects.get(code="box")
        tiles.base_unit = box
        tiles.save()
    draft_bill = bill(books, [("4", "45.00")])
    with org_context(org):
        line = draft_bill.lines.get()
        line.item = tiles
        line.save()
        BillLine._base_manager.filter(pk=line.pk).update(
            entered_unit=None, base_qty=None, base_unit_price=None
        )
    migration = import_module("numo9.purchases.migrations.0021_line_units")
    migration.existing_lines_in_base_units(apps, None)
    with org_context(org):
        line.refresh_from_db()
    assert line.entered_unit_id == box.pk  # the item's base unit
    assert (line.quantity, line.base_qty, line.base_unit_price) == (
        Decimal("4"),
        Decimal("4"),
        Decimal("45"),
    )


def test_a_line_keeps_the_unit_and_quantity_entered() -> None:
    books = bill_books()
    org = books["org"]
    draft_bill = bill(books, [("2", "60.00")])
    with org_context(org):
        box = Unit.objects.get(code="box")
        line = draft_bill.lines.get()
        line.entered_unit = box
        line.save()
        line.refresh_from_db()
    assert (line.entered_unit, line.entered_qty, line.unit_price_per_entered_unit) == (
        box,
        Decimal("2"),
        Decimal("60"),
    )
