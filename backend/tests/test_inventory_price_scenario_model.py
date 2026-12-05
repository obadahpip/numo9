"""H-12-T05: ``PriceScenario`` and ``PriceScenarioLine`` — draft by default, baseline period,
price list currency, one line per item, change / elasticity / rounding refusals, database checks,
audited scenario, forced RLS on both tables."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction

from numo9.audit.models import AuditEvent
from numo9.inventory.models import InventoryError
from numo9.inventory.pricing_models import PriceScenario, PriceScenarioLine
from numo9.items.models import PriceList
from numo9.tenancy.context import org_context
from tests.pricing_helpers import oct_, pricing_books

pytestmark = pytest.mark.django_db

D = Decimal


def scenario(books: dict[str, Any], **fields: Any) -> PriceScenario:
    values: dict[str, Any] = {
        "organisation": books["org"],
        "name": "  Winter   markdown ",
        "baseline_from": oct_(1),
        "baseline_to": oct_(31),
        "created_by": books["owner"],
    }
    values.update(fields)
    with org_context(books["org"]):
        made = PriceScenario(**values)
        made.save()
        return made


def line(books: dict[str, Any], made: PriceScenario, **fields: Any) -> PriceScenarioLine:
    values: dict[str, Any] = {
        "organisation": books["org"],
        "scenario": made,
        "item": books["chair"],
    }
    values.update(fields)
    with org_context(books["org"]):
        row = PriceScenarioLine(**values)
        row.clean()
        row.save()
        return row


def codes(error: InventoryError) -> dict[str, list[str]]:
    return {k: [str(e.code) for e in v] for k, v in error.error_dict.items()}


def test_both_tables_have_forced_rls() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relname, relrowsecurity AND relforcerowsecurity FROM pg_class WHERE relname IN"
            " ('inventory_pricescenario', 'inventory_pricescenarioline') ORDER BY relname"
        )
        assert cursor.fetchall() == [
            ("inventory_pricescenario", True),
            ("inventory_pricescenarioline", True),
        ]


def test_a_draft_scenario_with_lines_takes_its_price_lists_currency() -> None:
    books = pricing_books()
    org = books["org"]
    with org_context(org):
        usd = PriceList(organisation=org, name="Export", currency="USD")
        usd.save()
    made = scenario(books, price_list=usd)
    assert (made.name, made.status, made.source, made.currency) == (
        "Winter markdown", "draft", "manual", "USD",
    )  # fmt: skip
    assert made.is_draft and made.totals == {}
    first = line(books, made, current_price=D("120"), change_value=D("-10"), elasticity=D("-1.5"))
    assert (first.change_type, first.rounding, first.expected_units) == ("pct", "none", None)
    line(books, made, item=books["lamp"], change_type="target_price", change_value=D("64.99"))
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        PriceScenarioLine(organisation=org, scenario=made, item=books["chair"]).save()
    with org_context(org):
        assert made.lines.count() == 2
        events = AuditEvent.objects.filter(object_type="inventory.PriceScenario")
        assert list(events.values_list("action", flat=True)) == ["inventory.pricescenario.created"]


def test_refusals_name_their_field() -> None:
    books = pricing_books()
    with pytest.raises(InventoryError) as caught:
        scenario(books, name=" ")
    assert codes(caught.value) == {"name": ["inventory.scenario.name"]}
    with pytest.raises(InventoryError) as caught:
        scenario(books, baseline_from=oct_(31), baseline_to=oct_(1))
    assert codes(caught.value) == {"baseline_to": ["inventory.scenario.baseline"]}
    made = scenario(books)
    for fields, field in (
        ({"change_value": D("-100")}, "change_value"),
        ({"change_type": "target_margin", "change_value": D("100")}, "change_value"),
        ({"change_type": "target_price", "change_value": D("-1")}, "change_value"),
        ({"change_type": "double"}, "change_type"),
        ({"elasticity": D("-51")}, "elasticity"),
        ({"rounding": "10"}, "rounding"),
        ({"expected_units": D("-1")}, "expected_units"),
    ):
        with pytest.raises(InventoryError) as caught:
            line(books, made, **fields)
        assert list(codes(caught.value)) == [field], fields


def test_database_checks_hold() -> None:
    books = pricing_books()
    made = scenario(books)
    row = line(books, made)
    org = books["org"]
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        PriceScenario.objects.filter(pk=made.pk).update(status="applied")  # no list / date
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        PriceScenarioLine.objects.filter(pk=row.pk).update(projected_units=D("-1"))
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        PriceScenarioLine.objects.filter(pk=row.pk).update(elasticity=D("60"))
