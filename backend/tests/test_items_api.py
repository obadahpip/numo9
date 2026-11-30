"""H-01-T10 — items API ``/api/v1/o/<org>/inventory/items``: list with filters (type, category
subtree, status, search on name / SKU / barcode / code with exact matches first), detail, create,
update, archive / restore; serializer and model validation; the tracked-item account preview and
confirmation (H-01-T08); the type lock answers 409 (H-01-T09); without the Inventory product,
tracked items answer 402 while services stay available (accounting.items_basic)."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.items import guards
from numo9.items.models import Item
from numo9.ledger.models import Account
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.entitlement_helpers import package, subscribe
from tests.item_helpers import category
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    who = people(org)
    client = Client()
    client.force_login(who["owner"])
    return {"org": org, "client": client, "base": f"/api/v1/o/{org.public_id}/inventory/items"}


def post(client: Client, url: str, data: dict[str, Any] | None = None) -> Any:
    return client.post(url, data or {}, content_type="application/json")


def patch(client: Client, url: str, data: dict[str, Any]) -> Any:
    return client.patch(url, data, content_type="application/json")


def make(ctx: dict[str, Any], **fields: Any) -> dict[str, Any]:
    response = post(ctx["client"], ctx["base"], fields)
    assert response.status_code == 201, response.content
    return dict(response.json())


def test_create_detail_update_archive_restore(ctx: dict[str, Any]) -> None:
    client, base = ctx["client"], ctx["base"]
    made = make(
        ctx,
        code=" SV-1 ",
        name="Design consultation",
        type="service",
        sales_price="120",
        purchase_price="40",
        sku="sv-001",
    )
    assert (made["code"], made["type"], made["sales_price"], made["margin_pct"]) == (
        "SV-1",
        "service",
        "120.0000",
        "66.7",
    )
    url = f"{base}/{made['id']}"
    got = client.get(url).json()
    assert got["sku"] == "sv-001" and got["inventory_account"] is None
    changed = patch(client, url, {"name": "Design consult (hourly)", "sku": ""})
    assert changed.status_code == 200, changed.content
    assert (changed.json()["name"], changed.json()["sku"]) == ("Design consult (hourly)", None)
    archived = post(client, f"{url}/archive").json()
    assert archived["status"] == "archived" and archived["archived_at"]
    assert client.get(base).json()["count"] == 0
    assert client.get(base, {"status": "archived"}).json()["count"] == 1
    assert post(client, f"{url}/restore").json()["status"] == "active"


def test_validation_and_uniqueness(ctx: dict[str, Any]) -> None:
    client, base = ctx["client"], ctx["base"]
    assert post(client, base, {"name": "No code"}).json() == {"code": ["Give the item a code."]}
    make(ctx, code="CH-100", name="Chair", sku="CH-100")
    clash = post(client, base, {"code": "ch-100", "name": "Again", "sku": " ch-100 "})
    assert clash.status_code == 400
    assert clash.json() == {
        "code": [
            "CH-100 Chair already uses the code ch-100. Enter another code, or edit that item."
        ],
        "sku": ["CH-100 Chair already uses the SKU ch-100. Enter another SKU, or edit that item."],
    }
    negative = post(client, base, {"code": "X", "name": "X", "sales_price": "-1"})
    assert negative.json()["sales_price"][0] == "Enter a price of zero or more."
    unknown = post(client, base, {"code": "Y", "name": "Y", "category": str(ctx["org"].public_id)})
    assert unknown.json() == {"category": ["This category doesn't exist."]}


def test_list_filters_and_search(ctx: dict[str, Any]) -> None:
    client, base, org = ctx["client"], ctx["base"], ctx["org"]
    hardware = category(org, "Hardware")
    screws = category(org, "Screws", parent=hardware)
    other = category(org, "Garden")
    make(ctx, code="SC-1", name="Wood screw", category=str(screws.public_id), barcode="0012345")
    make(ctx, code="HM-1", name="Hammer", category=str(hardware.public_id), type="untracked")
    make(ctx, code="GL-1", name="Gloves", category=str(other.public_id), is_sold=False)
    make(ctx, code="SV-1", name="Screw removal service", type="service")

    def codes(**params: Any) -> list[str]:
        body = client.get(base, params).json()
        return [r["code"] for r in body["results"]]

    assert codes(category=str(hardware.public_id)) == ["HM-1", "SC-1"]  # the subtree
    assert codes(category="none") == ["SV-1"]
    assert codes(type="service") == ["SV-1"]
    assert codes(sold="false") == ["GL-1"]
    # Exact barcode / code / SKU first, then name matches.
    assert codes(q="screw") == ["SC-1", "SV-1"]
    assert codes(q="0012345") == ["SC-1"]
    assert codes(q="sv-1") == ["SV-1"]
    assert codes(ordering="-name")[0] == "SC-1"
    page = client.get(base, {"limit": 2}).json()
    assert (len(page["results"]), page["count"], page["next_offset"]) == (2, 4, 2)
    assert client.get(base, {"type": "nope"}).status_code == 400
    assert client.get(base, {"ordering": "pk"}).status_code == 400


def test_tracked_item_previews_then_creates_accounts(ctx: dict[str, Any]) -> None:
    client, base = ctx["client"], ctx["base"]
    preview = client.get(f"{base}/account-preview").json()
    assert preview["needs_confirmation"] is True
    assert [(a["code"], a["action"]) for a in preview["accounts"]] == [
        ("1500", "create"),
        ("5000", "create"),
    ]
    asked = post(client, base, {"code": "CH-100", "name": "Chair", "type": "tracked"})
    assert asked.status_code == 400
    assert asked.json()["code"] == "inventory.item.accounts_needed"
    with org_context(ctx["org"]):
        assert Account.objects.count() == 0 and Item.objects.count() == 0
    made = make(ctx, code="CH-100", name="Chair", type="tracked", provision_accounts=True)
    assert (made["inventory_account"]["code"], made["cogs_account"]["code"]) == ("1500", "5000")
    # The second tracked item takes the same accounts without asking.
    second = make(ctx, code="CH-200", name="Stool", type="tracked")
    assert second["inventory_account"]["id"] == made["inventory_account"]["id"]


def test_type_lock_answers_409(ctx: dict[str, Any]) -> None:
    made = make(ctx, code="CH-100", name="Chair", type="tracked", provision_accounts=True)
    guards.MOVEMENT_PROBES.append(lambda item: True)
    try:
        refused = patch(ctx["client"], f"{ctx['base']}/{made['id']}", {"type": "service"})
    finally:
        guards.MOVEMENT_PROBES.pop()
    assert refused.status_code == 409
    body = refused.json()
    assert body["code"] == "inventory.item.type_locked" and body["field"] == "type"
    assert body["detail"].startswith("CH-100 Chair has stock movements")
    with org_context(ctx["org"]):
        assert Item.objects.get(code="CH-100").type == "tracked"


@pytest.mark.gap("gap-14")
def test_without_inventory_tracked_items_answer_402_services_stay(ctx: dict[str, Any]) -> None:
    client, base = ctx["client"], ctx["base"]
    package("complete", ["accounting", "inventory"], "Complete")
    subscribe(ctx["org"], package("starter", ["accounting", "tax"], "Starter"))
    for response in (
        client.get(base, {"type": "tracked"}),
        post(client, base, {"code": "CH-300", "name": "Bench", "type": "tracked"}),
        client.get(f"{base}/account-preview"),
    ):
        assert response.status_code == 402, response.content
        payload = response.json()
        assert payload["code"] == "entitlement.feature_not_in_package"
        assert payload["product"] == "inventory"
        assert payload["packages"] == [{"code": "complete", "name": "Complete"}]
    service = make(ctx, code="SV-1", name="Delivery", type="service", sales_price="25")
    goods = make(ctx, code="BX-1", name="Gift box", type="untracked")
    body = client.get(base).json()
    assert ([r["code"] for r in body["results"]], body["inventory_included"]) == (
        ["BX-1", "SV-1"],
        False,
    )
    assert client.get(f"{base}/{service['id']}").status_code == 200
    changed = patch(client, f"{base}/{service['id']}", {"sales_price": "30"})
    assert changed.json()["sales_price"] == "30.0000"
    # Making an item tracked needs Inventory too.
    assert patch(client, f"{base}/{goods['id']}", {"type": "tracked"}).status_code == 402


def test_downgraded_org_reads_tracked_items_but_cannot_change_them(ctx: dict[str, Any]) -> None:
    client, base = ctx["client"], ctx["base"]
    tracked = make(ctx, code="CH-100", name="Chair", type="tracked", provision_accounts=True)
    subscribe(ctx["org"], package("starter", ["accounting", "tax"], "Starter"))
    read = client.get(f"{base}/{tracked['id']}")
    # Read retention (U-03): a downgraded product's data stays readable, never writable.
    assert read.status_code == 200
    assert [r["code"] for r in client.get(base).json()["results"]] == ["CH-100"]
    assert patch(client, f"{base}/{tracked['id']}", {"name": "Oak chair"}).status_code == 402
    assert post(client, f"{base}/{tracked['id']}/archive").status_code == 402


def test_permissions(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    made = make(ctx, code="SV-1", name="Delivery", type="service")
    seller = User.objects.create_user("sal@maple.ca", name="Sal")
    OrganisationMember.objects.create(organisation=org, user=seller, role="sales")
    employee = User.objects.create_user("emp@maple.ca", name="Emp")
    OrganisationMember.objects.create(organisation=org, user=employee, role="employee")
    sales, staff = Client(), Client()
    sales.force_login(seller)
    staff.force_login(employee)
    assert sales.get(ctx["base"]).status_code == 200  # picks items on invoices
    assert patch(sales, f"{ctx['base']}/{made['id']}", {"name": "X"}).status_code == 403
    assert staff.get(ctx["base"]).status_code == 403
    assert made["margin_pct"] is None
