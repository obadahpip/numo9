"""H-07-T02 — ``ReorderRule`` (item, location, reorder point, reorder qty, max level, use EOQ,
alert on).

Acceptance: the migration applies (row-level security); one live rule per item × location (a
deleted one doesn't count); quantities never negative and the max level not below the reorder
point (model and database); tracked items of the organisation only; a reorder point of zero
means no alerts; every change is audited."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction

from numo9.audit.models import AuditEvent
from numo9.inventory.models import InventoryError, ReorderRule
from numo9.items.models import Item
from numo9.tenancy.context import org_context
from tests.inventory_books import stock_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    return stock_books()


def rule(books: dict[str, Any], **fields: Any) -> ReorderRule:
    values: dict[str, Any] = {
        "item": books["chair"],
        "location": books["main"],
        "reorder_point": Decimal("20"),
        "reorder_qty": Decimal("48"),
        **fields,
    }
    with org_context(books["org"]):
        made = ReorderRule(organisation=books["org"], **values)
        made.save()
        return made


def test_table_has_row_level_security() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relrowsecurity FROM pg_class WHERE relname = %s", ["inventory_reorderrule"]
        )
        assert cursor.fetchone() == (True,)


def test_defaults_and_alerts_flag(books: dict[str, Any]) -> None:
    made = rule(books, max_level=Decimal("120"))
    assert (made.use_eoq, made.alert_on, made.alerts) == (False, "on_hand", True)
    assert not rule(books, location=books["store"], reorder_point=Decimal(0)).alerts


def test_one_live_rule_per_item_and_location(books: dict[str, Any]) -> None:
    first = rule(books)
    with transaction.atomic(), pytest.raises(IntegrityError):
        rule(books)
    with org_context(books["org"]):
        first.soft_delete()
    assert rule(books).pk != first.pk  # a deleted rule doesn't count


def test_quantities_and_max_level_are_checked(books: dict[str, Any]) -> None:
    with pytest.raises(InventoryError) as error:
        rule(books, reorder_point=Decimal("-1"))
    assert error.value.error_dict["reorder_point"][0].code == "inventory.reorder.negative"
    with pytest.raises(InventoryError) as error:
        rule(books, max_level=Decimal("10"))
    assert error.value.error_dict["max_level"][0].code == "inventory.reorder.max_below_point"
    # The database refuses what the model would (a raw update).
    made = rule(books)
    with transaction.atomic(), pytest.raises(IntegrityError):
        ReorderRule._base_manager.filter(pk=made.pk).update(max_level=Decimal("5"))
    with transaction.atomic(), pytest.raises(IntegrityError):
        ReorderRule._base_manager.filter(pk=made.pk).update(reorder_qty=Decimal("-2"))


def test_tracked_items_only(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        service = Item(organisation=books["org"], code="SV-1", name="Delivery", type="service")
        service.save()
    with pytest.raises(InventoryError) as error:
        rule(books, item=service)
    assert error.value.error_dict["item"][0].code == "inventory.reorder.not_tracked"


def test_changes_are_audited(books: dict[str, Any]) -> None:
    made = rule(books)
    with org_context(books["org"]):
        made.reorder_point = Decimal("25")
        made.save()
        events = AuditEvent.objects.filter(
            organisation=books["org"], object_type="inventory.ReorderRule"
        )
        assert events.count() == 2
