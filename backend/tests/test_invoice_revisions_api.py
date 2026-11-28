"""D-03b-T16 — the revisions API: ``GET revisions`` (with the version as ``ETag``), ``POST
revisions`` saved against ``If-Match`` (409 on a stale version, 428 without one, 400 with field
errors), ``POST revisions/preview`` (the AR / tax / journal deltas the confirmation dialog shows —
equal to what saving posts — and nothing written), ``GET revisions/<n>/diff``; an employee
can't revise; the routes are in the OpenAPI schema; the tenant sweep and permission check pass."""

from __future__ import annotations

from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command
from django.test import Client

from numo9.accounts.models import User
from numo9.banking.services import create_bank_account
from numo9.sales.models import Invoice, InvoiceRevision
from numo9.sales.posting import approve
from numo9.sales.receipts import receive_payment
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.journal_helpers import people
from tests.sales_helpers import DAY, draft, sales_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = sales_books()
    who = people(books["org"])
    client = Client()
    client.force_login(who["owner"])
    invoice = approve(draft(books, [("10", "100.00", "sales.ON.standard")]), who["owner"])
    url = f"/api/v1/o/{books['org'].public_id}/invoices/{invoice.public_id}"
    return {**books, **who, "client": client, "invoice": invoice, "url": url}


def lines(ctx: dict[str, Any], quantity: str) -> list[dict[str, Any]]:
    detail = ctx["client"].get(ctx["url"]).json()
    return [
        {
            "description": line["description"],
            "quantity": quantity if n == 0 else line["quantity"],
            "unit_price": line["unit_price"],
            "account": line["account"]["id"],
            "tax_code": line["tax_code"]["id"],
        }
        for n, line in enumerate(detail["lines"])
    ]


def post(ctx: dict[str, Any], path: str, data: dict[str, Any], **headers: str) -> Any:
    return ctx["client"].post(
        f"{ctx['url']}/{path}", data, content_type="application/json", headers=headers
    )


def test_list_preview_save_and_diff(ctx: dict[str, Any]) -> None:
    client, url, invoice = ctx["client"], ctx["url"], ctx["invoice"]
    detail = client.get(url)
    tag = detail["ETag"]
    assert tag == f'"v{detail.json()["version"]}"'
    listed = client.get(f"{url}/revisions")
    assert listed.status_code == 200 and listed["ETag"] == tag
    (zero,) = listed.json()["revisions"]
    assert (zero["revision"], zero["number_display"], zero["current"], zero["total"]) == (
        0,
        invoice.number,
        True,
        "1130.00",
    )
    assert zero["journal_post"]["number"] == invoice.journal_entry.number

    change = {"reason": "Nine hours, not ten", "lines": lines(ctx, "9")}
    shown = post(ctx, "revisions/preview", change, **{"If-Match": tag})
    assert shown.status_code == 200, shown.content
    preview = shown.json()
    assert preview["number_display"] == f"{invoice.number}-1"
    assert preview["totals"]["total"] == {
        "before": "1130.00",
        "after": "1017.00",
        "delta": "-113.00",
    }
    assert preview["ar"]["delta"] == "-113.00" and preview["ar"]["after"] == "1017.00"
    assert [(t["role"], t["delta"]) for t in preview["tax"]] == [("gst_hst_payable", "-13.00")]
    assert preview["journals"]["reverses"]["number"] == invoice.journal_entry.number
    assert preview["credit_released"] == "0.00" and preview["status_after"] == "approved"
    assert "lines[1]" in preview["changes"]
    with org_context(ctx["org"]):  # nothing written
        assert InvoiceRevision.objects.filter(invoice=invoice).count() == 1
        row = Invoice.objects.get(pk=invoice.pk)
        assert (str(row.total), f'"v{row.version}"') == ("1130.00", tag)

    saved = post(ctx, "revisions", change, **{"If-Match": tag})
    assert saved.status_code == 201, saved.content
    body = saved.json()
    assert body["revision"]["number_display"] == f"{invoice.number}-1"
    assert body["revision"]["journal_post"]["number"] == preview["journals"]["posts"]["number"]
    assert body["invoice"]["total"] == "1017.00"
    assert saved["ETag"] == f'"v{body["invoice"]["version"]}"' != tag
    listed = client.get(f"{url}/revisions").json()
    assert [(r["revision"], r["current"]) for r in listed["revisions"]] == [(1, True), (0, False)]
    assert listed["revisions"][1]["superseded_at"] is not None

    diff = client.get(f"{url}/revisions/1/diff").json()
    assert (diff["revision"], diff["against"]) == (1, 0)
    assert diff["totals"]["total"]["delta"] == "-113.00"
    assert [(row["line"], row["change"]) for row in diff["lines"]] == [(1, "changed")]
    assert diff["taxes"]  # HST per component
    assert client.get(f"{url}/revisions/0/diff").json()["against"] is None
    assert client.get(f"{url}/revisions/7/diff").status_code == 404
    assert client.get(f"{url}/revisions/1/diff", {"against": "5"}).status_code == 404


def test_stale_missing_and_invalid(ctx: dict[str, Any]) -> None:
    change = {"reason": "Fewer hours", "lines": lines(ctx, "8")}
    tag = ctx["client"].get(ctx["url"])["ETag"]
    assert post(ctx, "revisions", change, **{"If-Match": tag}).status_code == 201
    stale = post(ctx, "revisions", change, **{"If-Match": tag})
    assert (stale.status_code, stale.json()["code"]) == (409, "sales.revision.conflict")
    assert stale["ETag"] == f'"v{stale.json()["version"]}"' != tag
    assert post(ctx, "revisions/preview", change, **{"If-Match": tag}).status_code == 409
    missing = post(ctx, "revisions", change)
    assert (missing.status_code, missing.json()["code"]) == (
        428,
        "sales.revision.precondition_required",
    )
    fresh = stale["ETag"]
    unexplained = post(
        ctx, "revisions", {"reason": "", "lines": lines(ctx, "7")}, **{"If-Match": fresh}
    )
    assert unexplained.status_code == 400
    assert (unexplained.json()["code"], list(unexplained.json()["errors"])) == (
        "sales.revision.invalid",
        ["reason"],
    )
    by_body = post(ctx, "revisions", {"reason": "Seven", "version": int(fresh.strip('"v'))})
    assert by_body.status_code == 201  # the version may come in the body


def test_preview_shows_the_credit_released(ctx: dict[str, Any]) -> None:
    bank = create_bank_account(ctx["org"], type="chequing", display_name="TD Chequing")
    receive_payment(ctx["customers"]["ON"], bank, DAY, ctx["invoice"].total, ctx["owner"])
    tag = ctx["client"].get(ctx["url"])["ETag"]
    shown = post(
        ctx, "revisions/preview", {"reason": "Nine", "lines": lines(ctx, "9")}, **{"If-Match": tag}
    ).json()
    assert (shown["credit_released"], shown["status_after"], shown["ar"]["after"]) == (
        "113.00",
        "paid",
        "-113.00",
    )


def test_permissions_schema_and_sweep(ctx: dict[str, Any]) -> None:
    employee = User.objects.create_user("emp@refined.ca", name="Emp")
    OrganisationMember.objects.create(organisation=ctx["org"], user=employee, role="employee")
    client = Client()
    client.force_login(employee)
    tag = ctx["client"].get(ctx["url"])["ETag"]
    for path in ("revisions", "revisions/preview"):
        refused = client.post(
            f"{ctx['url']}/{path}",
            {"reason": "No"},
            content_type="application/json",
            headers={"If-Match": tag},
        )
        assert refused.status_code == 403
    schema = StringIO()
    call_command("spectacular", "--format", "openapi-json", stdout=schema)
    for path in ("revisions", "revisions/preview", "revisions/{revision}/diff"):
        assert f"/invoices/{{public_id}}/{path}" in schema.getvalue()
    call_command("tenant_sweep", stdout=StringIO())
    call_command("permission_check", stdout=StringIO())
