"""H-11-T10: the EOQ engine answers H-07's "use EOQ" rules — the suggestion row carries the EOQ,
safety stock, reorder point, the explanation and the formula versions used (API too); draft POs
record the versions in their audit event; a withheld EOQ falls back to the reorder qty with the
reason; the auto-draft setting (off by default) creates drafts only, never twice."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.urls import include, path

from numo9.audit.models import AuditEvent
from numo9.inventory.eoq import auto_draft
from numo9.inventory.eoq_derive import settings_of
from numo9.inventory.purchase_drafts import Pick, create_draft_pos
from numo9.inventory.suggestions import suggest
from numo9.purchases.models import PurchaseOrder
from numo9.tenancy.context import org_context
from tests.eoq_helpers import WILSON
from tests.reorder_helpers import item, reorder_books, rule, stock, supplier

pytestmark = pytest.mark.django_db
urlpatterns = [path("api/v1/", include("numo9.inventory.urls"))]
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    from numo9.inventory.models import EoqParameters

    books = reorder_books()
    chair = item(books, "CH-100", "Oak dining chair", purchase_price=D("17"))
    supplier(books, chair, last_cost=D("18.50"), min_order_qty=D(12))
    stock(books, chair, "5")
    books["rule"] = rule(books, chair, reorder_point=D(20), reorder_qty=D(48), use_eoq=True)
    with org_context(books["org"]):
        EoqParameters(organisation=books["org"], item=chair, **WILSON).save()
    stain = item(books, "PT-500", "Stain", purchase_price=D("7.80"))
    supplier(books, stain, who="other")
    rule(books, stain, reorder_point=D(12), reorder_qty=D(24), use_eoq=True)
    return books


def test_suggestion_row_carries_the_eoq_and_formula_versions(books: dict[str, Any]) -> None:
    found = {s.item.code: s for s in suggest(books["org"])}
    chair = found["CH-100"]
    assert (chair.eoq_status, chair.eoq, chair.qty) == ("used", D("244.95"), D(252))
    assert chair.formula_versions["inventory.eoq"]["version"] == 1
    assert set(chair.formula_versions) == {
        "inventory.eoq",
        "inventory.safety_stock",
        "inventory.reorder_point",
    }
    assert chair.eoq_detail.safety_stock == D("14.80")
    stain = found["PT-500"]
    assert (stain.eoq_status, stain.qty, stain.formula_versions) == ("withheld", D(24), {})
    assert stain.eoq_message.startswith("No demand for PT-500")

    client = Client()
    client.force_login(books["owner"])
    body = client.get(f"/api/v1/o/{books['org'].public_id}/inventory/reorder/suggestions").json()
    rows = {r["item"]["code"]: r for g in body["groups"] for r in g["rows"]}
    row = rows["CH-100"]
    assert (row["eoq"], row["qty"], row["eoq_status"]) == ("244.95", "252", "used")
    assert (row["safety_stock"], row["eoq_reorder_point"]) == ("14.8", "44.39")
    assert row["formula_versions"]["inventory.eoq"]["is_default"] is True
    assert row["explanation"]["formulas"][0]["expression"] == "sqrt(2*D*S/H)"
    assert rows["PT-500"]["eoq_message"].startswith("No demand") and rows["PT-500"]["explanation"]


def test_draft_po_records_the_formula_versions(books: dict[str, Any]) -> None:
    orders = create_draft_pos(books["org"], books["owner"], [Pick(books["rule"])])
    assert len(orders) == 1 and orders[0].status == "draft"
    with org_context(books["org"]):
        line = orders[0].lines.get()
        event = AuditEvent.objects.get(action="inventory.reorder.drafted")
    assert line.quantity == D(252)
    (meta_line,) = event.meta["lines"]
    assert (meta_line["item"], meta_line["qty"], meta_line["eoq_status"]) == (
        "CH-100",
        "252",
        "used",
    )
    assert meta_line["formula_versions"]["inventory.eoq"]["key"] == "inventory.eoq"


def test_auto_draft_is_off_by_default_and_never_drafts_twice(books: dict[str, Any]) -> None:
    assert auto_draft(books["org"]) == []
    found = settings_of(books["org"])
    found.auto_draft = True
    with org_context(books["org"]):
        found.save()
    made = auto_draft(books["org"])
    assert sorted(o.contact.display_name for o in made) == [
        "Cedar Supply Co.",
        "Maple Hardware Ltd",
    ]
    assert all(o.status == "draft" for o in made)  # drafts only, never submitted
    assert auto_draft(books["org"]) == []  # the items are already on a draft PO
    with org_context(books["org"]):
        assert PurchaseOrder.objects.filter(status="draft").count() == 2
