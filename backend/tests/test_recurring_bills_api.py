"""E-03-T07 — the recurring bills API, mirroring recurring invoices (D-04-T07): CRUD (version
check), pause / resume and the status tabs, the preview of the next bill equal to the bill the
generator then makes (placeholders and the supplier invoice number resolved), the history, the
schedule panel; an approving template needs the approve permission; OpenAPI, tenant sweep and the
permission check."""

from __future__ import annotations

import datetime as dt
from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command
from django.test import Client
from freezegun import freeze_time

from numo9.purchases.models import Bill
from numo9.purchases.recurring_bills import generate_due
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill_books, member

pytestmark = pytest.mark.django_db
TODAY = "2026-06-10 15:00:00"  # 10 June in Toronto


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = bill_books()
    client = Client()
    client.force_login(books["owner"])
    return {
        **books,
        "client": client,
        "base": f"/api/v1/o/{books['org'].public_id}/recurring-bills",
    }


def body(ctx: dict[str, Any], **over: Any) -> dict[str, Any]:
    return {
        "name": "Office rent",
        "supplier": str(ctx["supplier"].public_id),
        "supplier_invoice_no": "RENT-{{month}}-{{year}}",
        "reference": "Rent {{month}}",
        "rrule": "FREQ=MONTHLY",
        "start_date": "2026-06-15",
        "tax_mode": "no_tax",
        "mode": "draft",
        "lines": [
            {
                "description": "Rent — {{month}} {{year}}",
                "quantity": "1",
                "unit_price": "2500.00",
                "account": str(ctx["expense"].public_id),
            }
        ],
        **over,
    }


def post(client: Client, url: str, data: dict[str, Any] | None = None) -> Any:
    return client.post(url, data or {}, content_type="application/json")


def patch(client: Client, url: str, data: dict[str, Any]) -> Any:
    return client.patch(url, data, content_type="application/json")


@freeze_time(TODAY)
def test_create_edit_pause_list_and_delete(ctx: dict[str, Any]) -> None:
    client, base = ctx["client"], ctx["base"]
    made = post(client, base, body(ctx))
    assert made.status_code == 201, made.content
    template = made.json()
    assert (template["status"], template["next_run"]) == ("active", "2026-06-15")
    assert template["lines"][0]["description"] == "Rent — {{month}} {{year}}"
    assert "po_line" not in template["lines"][0] and "net" not in template["lines"][0]
    url = f"{base}/{template['id']}"
    edited = patch(client, url, {**body(ctx, name="Rent"), "version": template["version"]})
    assert edited.status_code == 200 and edited.json()["version"] == template["version"] + 1
    stale = patch(client, url, {**body(ctx), "version": template["version"]})
    assert (stale.status_code, stale.json()["code"]) == (409, "purchases.recurring.stale")
    later = patch(client, url, body(ctx, start_date="2026-01-31"))
    assert later.json()["next_run"] == "2026-06-30"
    paused = post(client, f"{url}/pause").json()
    assert paused["status"] == "paused"
    assert client.get(base, {"status": "paused"}).json()["count"] == 1
    assert post(client, f"{url}/resume").json()["status"] == "active"
    assert client.get(base, {"q": "Rent"}).json()["counts"] == {
        "active": 1,
        "paused": 0,
        "ended": 0,
    }
    bad = post(client, base, body(ctx, supplier_invoice_no="RENT-{{mnth}}"))
    assert bad.status_code == 400 and bad.json()["code"] == "purchases.recurring.pattern_unknown"
    schedule = post(
        client,
        f"{base}/schedule",
        {"rrule": "FREQ=MONTHLY", "start_date": "2026-06-15", "count": 3},
    ).json()
    assert schedule["dates"] == ["2026-06-15", "2026-07-15", "2026-08-15"]
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404


@freeze_time(TODAY)
def test_preview_equals_the_generated_bill_and_history(ctx: dict[str, Any]) -> None:
    client, base, org = ctx["client"], ctx["base"], ctx["org"]
    template = post(client, base, body(ctx)).json()
    url = f"{base}/{template['id']}"
    shown = client.get(f"{url}/preview").json()
    assert shown["dates"][:2] == ["2026-06-15", "2026-07-15"]
    preview = shown["bill"]
    assert preview["supplier_invoice_no"] == "RENT-June-2026"
    assert preview["lines"][0]["description"] == "Rent — June 2026"
    assert preview["total"] == "2500.00"
    with org_context(org):
        assert not Bill.objects.exists()  # the preview kept nothing
    not_one = client.get(f"{url}/preview", {"date": "2026-06-16"})
    assert not_one.json()["code"] == "purchases.recurring.not_an_occurrence"
    with org_context(org):
        generate_due(org, dt.date(2026, 6, 15))
        made = Bill.objects.get()
        assert made.supplier_invoice_no == preview["supplier_invoice_no"]
        assert str(made.total) == preview["total"]
    history = client.get(f"{url}/history").json()
    assert history["counts"]["created"] == 1
    assert history["results"][0]["bill"]["supplier_invoice_no"] == "RENT-June-2026"


@freeze_time(TODAY)
def test_permissions_schema_and_sweep(ctx: dict[str, Any]) -> None:
    employee = member(ctx["org"], "emp@refined.ca", "employee")
    client = Client()
    client.force_login(employee)
    assert post(client, ctx["base"], body(ctx, mode="approve")).status_code == 403
    assert post(ctx["client"], ctx["base"], body(ctx, mode="approve")).status_code == 201
    schema = StringIO()
    call_command("spectacular", "--format", "openapi-json", stdout=schema)
    for path in (
        "recurring-bills",
        "recurring-bills/{public_id}/preview",
        "recurring-bills/{public_id}/history",
        "recurring-bills/{public_id}/pause",
        "recurring-bills/{public_id}/resume",
        "recurring-bills/schedule",
    ):
        assert f"/api/v1/o/{{org}}/{path}" in schema.getvalue(), path
    call_command("tenant_sweep", stdout=StringIO())
    call_command("permission_check", stdout=StringIO())
