"""H-11-T09: EoqEngine.suggest — the default Wilson fixture (D 1200, S 50, H 2 → EOQ 244.95 →
245), safety stock from the service level, reorder point, MOQ / pack rounding, the formula
versions used and the explanation payload; a client formula approved for the organisation wins."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.formulas import services
from numo9.inventory.eoq import EoqEngine
from tests.auth_helpers import make_user
from tests.eoq_helpers import eoq_params, preferred
from tests.inventory_books import stock_books

pytestmark = pytest.mark.django_db
D = Decimal
DAY = dt.date(2026, 12, 1)


@pytest.fixture
def books() -> dict[str, Any]:
    return stock_books()


def test_default_wilson_fixture(books: dict[str, Any]) -> None:
    eoq_params(books)
    found = EoqEngine(books["org"], on=DAY).suggest(books["chair"], books["main"])
    assert found.ok and found.message == ""
    assert found.eoq == D("244.95")
    assert found.qty == D(245)
    # z = norm_ppf(0.95) = 1.644853626951; SS = z × 3 × √9 = 14.8037 → 14.80
    assert found.safety_stock == D("14.80")
    # ROP = 1200 / 365 × 9 + 14.8037 = 44.39
    assert found.reorder_point == D("44.39")
    assert found.inputs["z"] == D("1.644853626951") and found.inputs["d"] == D("3.2877")
    assert set(found.versions) == {
        "inventory.eoq",
        "inventory.safety_stock",
        "inventory.reorder_point",
    }
    eoq_ref = found.versions["inventory.eoq"]
    assert (eoq_ref["version"], eoq_ref["scope"], eoq_ref["is_default"]) == (1, "platform", True)
    explained = found.explanation()
    assert explained["status"] == "ok" and explained["qty"] == "245"
    first = explained["formulas"][0]
    assert first["expression"] == "sqrt(2*D*S/H)" and first["result"] == "244.95"
    assert [i["name"] for i in first["inputs"]] == ["D", "S", "H"]
    assert first["inputs"][0] == {"name": "D", "label": "Annual demand", "unit": "units/year",
                                  "value": "1200.0000"}  # fmt: skip
    assert explained["notes"] == []  # everything typed, lead time from the parameters


def test_moq_rounding_supplier_lead_time_and_typed_safety_stock(books: dict[str, Any]) -> None:
    eoq_params(books, lead_time_days=None, safety_stock=D(20))
    preferred(books, min_order_qty=D(12), lead_time_days=14)
    found = EoqEngine(books["org"], on=DAY).suggest(books["chair"], books["main"])
    assert found.qty == D(252) and found.moq == D(12)  # 244.95 → 245 → 21 packs of 12
    assert found.safety_stock == D("20.00")
    assert "inventory.safety_stock" not in found.versions
    assert found.reorder_point == D("66.03")  # 1200 / 365 × 14 + 20
    assert [n["code"] for n in found.notes] == ["safety_stock_typed"]


def test_location_row_wins_and_holding_cost_from_percent(books: dict[str, Any]) -> None:
    eoq_params(books)
    eoq_params(books, location=books["store"], holding_mode="percent", holding_cost=D(40))
    engine = EoqEngine(books["org"], on=DAY)
    store = engine.suggest(books["chair"], books["store"])
    assert store.inputs["H"] == D("2.0000")  # 40 % of the 5.00 purchase price
    assert store.inputs["unit_cost"] == D(5)
    assert any(n["code"] == "holding_percent" for n in store.notes)
    assert engine.suggest(books["chair"], books["main"]).inputs["H"] == D(2)


def test_client_formula_for_the_organisation_is_used_and_recorded(books: dict[str, Any]) -> None:
    eoq_params(books)
    author, approver = make_user("author@maple.ca"), make_user("approver@maple.ca")
    platform = services.resolve("inventory.eoq")
    assert platform is not None
    client = services.create_draft(
        key="inventory.eoq", name="Client EOQ", expression="sqrt(2*D*S/H) * 1.1",
        inputs=platform.inputs, output_unit="units/order", effective_from=dt.date(2026, 11, 12),
        organisation=books["org"], user=author,
    )  # fmt: skip
    services.approve(client, approver)
    found = EoqEngine(books["org"], on=DAY).suggest(books["chair"], books["main"])
    assert found.eoq == D("269.44") and found.qty == D(270)
    ref = found.versions["inventory.eoq"]
    assert (ref["scope"], ref["version"], ref["owner"]) == ("organisation", 1, books["org"].name)
    before = EoqEngine(books["org"], on=dt.date(2026, 11, 11)).suggest(
        books["chair"], books["main"]
    )
    assert before.eoq == D("244.95")  # the client version applies from 12 Nov only
