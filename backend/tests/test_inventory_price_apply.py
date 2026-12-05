"""H-12-T08: applying a scenario — new effective-dated PriceListItem rows, the previous price ends
the day before, audited, permission inventory.pricing.apply. Live prices are unchanged before
apply; after apply the new price is used from the effective date."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db.models import F

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.inventory.models import InventoryError
from numo9.inventory.price_scenarios import create_scenario
from numo9.inventory.pricing_apply import PricingForbidden, apply_preview, apply_scenario
from numo9.items.models import PriceList, PriceListItem
from numo9.items.pricing import resolve_price
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.pricing_helpers import oct_, scenario_books

pytestmark = pytest.mark.django_db

D = Decimal
TODAY = dt.date(2026, 12, 1)
JAN4 = dt.date(2027, 1, 4)


@pytest.fixture(autouse=True)
def frozen_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("numo9.inventory.pricing_apply._today", lambda organisation: TODAY)


def markdown(books: dict[str, Any]) -> Any:
    org = books["org"]
    with org_context(org):
        scenario = create_scenario(
            org, name="Winter markdown", user=books["owner"],
            item_ids=[books[k].pk for k in ("chair", "table", "lamp", "delivery")],
            change_value=D("-10"), rounding="99", baseline=(oct_(1), oct_(31)), today=TODAY,
        )  # fmt: skip
    return scenario


def prices(books: dict[str, Any], key: str) -> list[tuple[Any, Any, Decimal]]:
    with org_context(books["org"]):
        return [
            (e.valid_from, e.valid_to, e.price)
            for e in PriceListItem.objects.filter(
                price_list=books["retail"], item=books[key]
            ).order_by(F("valid_from").asc(nulls_first=True))
        ]


def test_preview_then_apply_writes_effective_dated_prices() -> None:
    books = scenario_books()
    org = books["org"]
    with org_context(org):  # the table already has a price planned from Feb 1
        PriceListItem.objects.filter(price_list=books["retail"], item=books["table"]).update(
            valid_to=dt.date(2027, 1, 31)
        )
        PriceListItem(
            organisation=org, price_list=books["retail"], item=books["table"], price=D("950"),
            valid_from=dt.date(2027, 2, 1),
        ).save()  # fmt: skip
    scenario = markdown(books)
    preview = apply_preview(scenario, books["retail"], JAN4, books["owner"])
    rows = {r["item"]["code"]: r for r in preview["rows"]}
    assert preview["applied"] is False
    assert preview["counts"] == {"changed": 3, "new": 1, "skipped": 0, "failed": 0}
    assert rows["CH-100"] == {
        "item": rows["CH-100"]["item"], "outcome": "will_change", "old_price": "120.00",
        "new_price": "107.99", "from": "2027-01-04", "old_ends": "2027-01-03", "until": None,
        "reason": "", "warnings": [],
    }  # fmt: skip
    assert rows["TB-200"]["until"] == "2027-01-31"  # ends before the planned Feb price
    assert rows["DLV"]["outcome"] == "will_add" and rows["DLV"]["old_price"] is None
    # Nothing changed yet: live prices, rows and status as they were.
    assert prices(books, "chair") == [(None, None, D("120"))]
    assert resolve_price(books["chair"], on=JAN4).price == D("120")
    assert scenario.status == "draft"

    result = apply_scenario(scenario, books["retail"], JAN4, books["owner"])
    assert result["counts"] == {"changed": 3, "new": 1, "skipped": 0, "failed": 0}
    assert prices(books, "chair") == [
        (None, dt.date(2027, 1, 3), D("120")), (JAN4, None, D("107.99")),
    ]  # fmt: skip
    assert prices(books, "table") == [
        (None, dt.date(2027, 1, 3), D("900")), (JAN4, dt.date(2027, 1, 31), D("809.99")),
        (dt.date(2027, 2, 1), None, D("950")),
    ]  # fmt: skip
    assert resolve_price(books["chair"], on=dt.date(2027, 1, 3)).price == D("120")
    assert resolve_price(books["chair"], on=JAN4).price == D("107.99")
    assert resolve_price(books["delivery"], on=JAN4).price == D("44.99")
    assert resolve_price(books["delivery"], on=dt.date(2027, 1, 3)).price == D("50")  # base
    scenario.refresh_from_db()
    assert (scenario.status, scenario.applied_price_list, scenario.applied_from) == (
        "applied", books["retail"], JAN4,
    )  # fmt: skip
    assert scenario.applied_by == books["owner"] and scenario.applied_at is not None
    with org_context(org):
        events = AuditEvent.objects.filter(
            object_type="items.PriceListItem", batch_id__isnull=False
        )
        assert events.filter(action__endswith=".created").count() == 4
        assert events.filter(action__endswith=".updated").count() == 3
        assert {str(b) for b in events.values_list("batch_id", flat=True)} == {
            result["audit_batch"]
        }  # one audit batch, named in the result
    # Applying twice is refused: the scenario isn't a draft any more.
    with pytest.raises(InventoryError) as caught:
        apply_scenario(scenario, books["retail"], JAN4, books["owner"])
    assert caught.value.error_dict["status"][0].code == "inventory.scenario.not_draft"


def test_a_price_starting_on_the_date_is_left_alone_and_unchanged_prices_skipped() -> None:
    books = scenario_books()
    org = books["org"]
    with org_context(org):
        PriceListItem.objects.filter(price_list=books["retail"], item=books["lamp"]).update(
            valid_to=dt.date(2027, 1, 3)
        )
        PriceListItem(
            organisation=org, price_list=books["retail"], item=books["lamp"], price=D("85"),
            valid_from=JAN4,
        ).save()  # fmt: skip
    scenario = markdown(books)
    with org_context(org):
        line = scenario.lines.get(item=books["table"])
        line.projected_price = D("900")
        line.save()
    result = apply_scenario(scenario, books["retail"], JAN4, books["owner"])
    rows = {r["item"]["code"]: r for r in result["rows"]}
    assert rows["LMP-30"]["outcome"] == "skipped"
    assert rows["LMP-30"]["reason"] == "A price already starts on 2027-01-04: it is left as it is."
    assert rows["TB-200"] == rows["TB-200"] | {"outcome": "skipped", "reason": "Price unchanged."}
    assert prices(books, "lamp")[-1] == (JAN4, None, D("85"))


def test_refusals_permission_currency_and_date() -> None:
    books = scenario_books()
    org = books["org"]
    scenario = markdown(books)
    clerk = User.objects.create_user("lee@maple.ca", name="Lee Sales")
    OrganisationMember.objects.create(organisation=org, user=clerk, role="sales")
    with pytest.raises(PricingForbidden) as forbidden:
        apply_scenario(scenario, books["retail"], JAN4, clerk)
    assert forbidden.value.status_code == 403
    with org_context(org):
        usd = PriceList(organisation=org, name="Export", currency="USD")
        usd.save()
    with pytest.raises(InventoryError) as caught:
        apply_preview(scenario, usd, JAN4, books["owner"])
    assert caught.value.error_dict["price_list"][0].code == "inventory.scenario.currency"
    assert "Export is in USD but the scenario's prices are in CAD" in str(caught.value)
    with pytest.raises(InventoryError) as caught:
        apply_scenario(scenario, books["retail"], dt.date(2026, 11, 30), books["owner"])
    assert caught.value.error_dict["effective_from"][0].code == "inventory.scenario.effective_from"
    assert prices(books, "chair") == [(None, None, D("120"))]
    scenario.refresh_from_db()
    assert scenario.status == "draft"
