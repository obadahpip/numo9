"""H-12-T02: ``VariableCostRule`` — scope item / category / organisation, amount per unit / % of
revenue / % of cost, optional account, effective dates; refusals in words; audited; RLS."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction

from numo9.audit.models import AuditEvent
from numo9.inventory.models import InventoryError
from numo9.inventory.pricing_models import VariableCostRule
from numo9.items.models import ItemCategory
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.inventory_helpers import tracked_item
from tests.movement_helpers import movement_books

pytestmark = pytest.mark.django_db

D = Decimal
JAN = dt.date(2026, 1, 1)


def rule(books: dict[str, Any], **fields: object) -> VariableCostRule:
    values: dict[str, object] = {
        "organisation": books["org"],
        "scope": "organisation",
        "kind": "commission",
        "basis": "pct_revenue",
        "value": D("6"),
        "effective_from": JAN,
        "created_by": books["owner"],
    }
    values.update(fields)
    with org_context(books["org"]):
        made = VariableCostRule(**values)
        made.save()
        return made


def refusal(books: dict[str, Any], **fields: object) -> dict[str, list[str]]:
    with pytest.raises(InventoryError) as caught:
        rule(books, **fields)
    return {k: [str(e.code) for e in v] for k, v in caught.value.error_dict.items()}


def test_table_and_columns_exist_with_forced_rls() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class"
            " WHERE relname = 'inventory_variablecostrule'"
        )
        assert cursor.fetchone() == (True, True)


def test_rules_of_each_scope_and_basis_with_their_cost() -> None:
    books = movement_books()
    org = books["org"]
    with org_context(org):
        dining = ItemCategory(organisation=org, name="Dining")
        dining.save()
    org_rule = rule(books)
    cat_rule = rule(
        books, scope="category", category=dining, kind="packaging", basis="amount", value=D("1.50")
    )
    item_rule = rule(
        books,
        scope="item",
        item=books["chair"],
        kind="freight_out",
        basis="pct_cost",
        value=D("10"),
        account=books["cogs"],
        effective_to=dt.date(2026, 12, 31),
    )
    assert org_rule.cost(D(3), D("60.00"), D("15.00")) == D("3.6")
    assert cat_rule.cost(D(3), D("60.00"), D("15.00")) == D("4.5")
    assert item_rule.cost(D(3), D("60.00"), D("15.00")) == D("1.5")
    assert item_rule.covers(dt.date(2026, 12, 31)) and not item_rule.covers(dt.date(2027, 1, 1))
    assert org_rule.covers(dt.date(2099, 1, 1))
    assert (cat_rule.target_id, item_rule.target_id) == (dining.pk, books["chair"].pk)
    # Audited: one "created" event per rule.
    with org_context(org):
        events = AuditEvent.objects.filter(object_type="inventory.VariableCostRule")
        assert (
            sorted(events.values_list("action", flat=True))
            == ["inventory.variablecostrule.created"] * 3
        )


def test_refusals_name_their_field() -> None:
    books = movement_books()
    assert refusal(books, scope="item") == {"item": ["inventory.varcost.item"]}
    assert refusal(books, scope="category") == {"category": ["inventory.varcost.category"]}
    assert refusal(books, value=D("101")) == {"value": ["inventory.varcost.value"]}
    assert refusal(books, value=D("-1"), basis="amount") == {"value": ["inventory.varcost.value"]}
    assert refusal(books, effective_to=dt.date(2025, 12, 31)) == {
        "effective_to": ["inventory.varcost.range"]
    }
    assert refusal(books, kind="rent") == {"kind": ["inventory.varcost.kind"]}
    # The same kind for the same scope never overlaps in time; another kind may.
    rule(books, effective_to=dt.date(2026, 6, 30))
    with pytest.raises(InventoryError) as caught:
        rule(books, effective_from=dt.date(2026, 6, 1))
    assert "2026-01-01 to 2026-06-30" in str(caught.value)
    assert caught.value.error_dict["effective_from"][0].code == "inventory.varcost.overlap"
    rule(books, effective_from=dt.date(2026, 7, 1))  # right after: allowed
    rule(books, kind="payment_processing", value=D("2.5"))
    # An amount above 100 is fine (it isn't a percentage).
    rule(books, kind="freight_out", basis="amount", value=D("125"))


def test_another_organisations_item_is_refused_and_the_database_checks_hold() -> None:
    books = movement_books()
    other = Organisation.objects.create(name="Northwind Traders")
    foreign = tracked_item(other, "NW-1")
    assert refusal(books, scope="item", item=foreign) == {"item": ["inventory.varcost.item"]}
    made = rule(books)
    with org_context(books["org"]), pytest.raises(IntegrityError), transaction.atomic():
        VariableCostRule.objects.filter(pk=made.pk).update(scope="item")
    with org_context(books["org"]), pytest.raises(IntegrityError), transaction.atomic():
        VariableCostRule.objects.filter(pk=made.pk).update(value=D("150"))
