"""H-02-T09 — the base-unit change guard and the unit-in-use delete guard.

Acceptance: 409 with an explanatory message — changing the base unit of an item with stock
movements or document lines in that unit (``inventory.item.base_unit_locked``), and deleting a
unit an item or a line uses (``inventory.unit.in_use``, through the units API of H-02-T10; here
the guard itself).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.items import guards
from numo9.items.guards import UnitInUse, base_unit_lock, delete_unit, unit_usage
from numo9.items.models import Item, ItemsError, Unit, UnitConversion
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill, bill_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    books = bill_books()
    client = Client()
    client.force_login(books["owner"])
    books["client"] = client
    books["items"] = f"/api/v1/o/{books['org'].public_id}/inventory/items"
    with org_context(books["org"]):
        chair = Item(organisation=books["org"], code="CH-100", name="Oak dining chair")
        chair.save()
    books["chair"] = chair
    return books


def unit(org: Any, code: str) -> Unit:
    with org_context(org):
        found: Unit = Unit.objects.get(code=code, deleted_at__isnull=True)
        return found


def on_a_bill(books: dict[str, Any], item: Item) -> None:
    made = bill(books, [("2", "10.00")])
    with org_context(books["org"]):
        line = made.lines.get()
        line.item = item
        line.save()


# ---- base-unit change guard ---------------------------------------------------------------------


def test_the_base_unit_changes_freely_while_unused(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        chair = books["chair"]
        chair.base_unit = unit(org, "box")
        chair.save()
    assert base_unit_lock(chair) is None


def test_lines_in_the_base_unit_lock_it_with_a_409(books: dict[str, Any]) -> None:
    org = books["org"]
    on_a_bill(books, books["chair"])
    with org_context(org), pytest.raises(ItemsError) as refused:
        chair = Item.objects.get(pk=books["chair"].pk)
        chair.base_unit = unit(org, "box")
        chair.save()
    error = refused.value.error_dict["base_unit"][0]
    assert error.code == "inventory.item.base_unit_locked"
    answer = books["client"].patch(
        f"{books['items']}/{books['chair'].public_id}",
        {"base_unit": str(unit(org, "box").public_id)},
        content_type="application/json",
    )
    assert answer.status_code == 409, answer.json()
    body = answer.json()
    assert (body["code"], body["field"]) == ("inventory.item.base_unit_locked", "base_unit")
    assert "CH-100 Oak dining chair is on 1 document lines" in body["detail"]
    assert "Add a conversion instead" in body["detail"]
    # Other changes still save, and the item says why the unit is locked.
    other = books["client"].patch(
        f"{books['items']}/{books['chair'].public_id}",
        {"sales_unit": str(unit(org, "box").public_id), "quantity_precision": 0},
        content_type="application/json",
    )
    assert other.status_code == 200, other.json()
    assert other.json()["sales_unit"]["code"] == "box"
    assert other.json()["base_unit"]["code"] == "ea"
    assert other.json()["base_unit_locked"]


def test_stock_movements_lock_it(books: dict[str, Any], monkeypatch: Any) -> None:
    # H-04 registers its movements in MOVEMENT_PROBES: a probe saying "yes" locks the unit.
    monkeypatch.setattr(guards, "MOVEMENT_PROBES", [lambda item: True])
    org = books["org"]
    with org_context(org), pytest.raises(ItemsError) as refused:
        chair = Item.objects.get(pk=books["chair"].pk)
        chair.base_unit = unit(org, "box")
        chair.save()
    message = str(refused.value.error_dict["base_unit"][0].message)
    assert "has stock movements" in message
    assert "restate past quantities" in message


# ---- unit-in-use delete guard -------------------------------------------------------------------


def test_a_unit_an_item_uses_cant_be_deleted(books: dict[str, Any]) -> None:
    org = books["org"]
    box = unit(org, "box")
    with org_context(org):
        chair = books["chair"]
        chair.purchase_unit = box
        chair.save()
        with pytest.raises(UnitInUse) as refused:
            delete_unit(box)
    assert refused.value.code == "inventory.unit.in_use"
    assert refused.value.message.startswith("Box can't be deleted: 1 items and 0 document lines")
    assert unit(org, "box").deleted_at is None


def test_a_unit_entered_on_a_line_cant_be_deleted(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        hour = Unit.objects.get(code="h")
    made = bill(books, [("3", "75.00")])
    with org_context(org):
        line = made.lines.get()
        line.entered_unit = hour
        line.save()
        assert unit_usage(hour)["lines"] == 1
        with pytest.raises(UnitInUse):
            delete_unit(hour)


def test_an_unused_unit_is_deleted_with_its_conversions(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        dozen = Unit.objects.get(code="dz")
        assert unit_usage(dozen) == {"items": 0, "lines": 0, "conversions": 1}  # 1 dz = 12 ea
        delete_unit(dozen)
        dozen.refresh_from_db()
        assert dozen.deleted_at is not None
        assert not UnitConversion.objects.filter(from_unit=dozen, deleted_at__isnull=True).exists()


def test_usage_counts_items_by_any_of_their_units(books: dict[str, Any]) -> None:
    org = books["org"]
    each = unit(org, "ea")
    with org_context(org):
        Item(
            organisation=org, code="SC-8", name="Screws", sales_unit=each, purchase_price=Decimal(1)
        ).save()
        assert unit_usage(each)["items"] == 2  # the chair's and the screws' base unit
