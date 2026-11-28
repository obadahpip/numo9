"""D-09-T05 — API ``/api/v1/o/<org>/sales/overview`` and ``/invoices?tab=`` (and the bulk
actions' endpoints).

Acceptance: the routes are in the OpenAPI schema; every overview tile equals the list tab of the
same key (count and amount — gap-06) and links to ``…/sales/invoices?tab=<key>``; each card can be
asked for alone (``section``); the list answers every tab with the counts of all tabs, the
Overdue rows, the revised invoice at its current number, the Credit notes tab's credit notes,
voided invoices only with ``show_voided``; bad tabs, sorts and dates are 400 with their code; a
bulk job is started (202), polled with a row per invoice, its file downloaded, and is invisible
to another person.
"""

from __future__ import annotations

from decimal import Decimal
from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command
from django.test import Client
from freezegun import freeze_time

from numo9.accounts.models import User
from numo9.sales.bulk import JOB, run_sales_bulk_job
from numo9.tenancy.models import OrganisationMember
from tests.job_helpers import deliver
from tests.sales_list_helpers import EXPECTED_TABS, NOW, TODAY, sales_list_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    with freeze_time(NOW):
        books = sales_list_books()
    client = Client()
    client.force_login(books["owner"])
    org = books["org"].public_id
    return {
        **books,
        "client": client,
        "list": f"/api/v1/o/{org}/invoices",
        "overview": f"/api/v1/o/{org}/sales/overview",
    }


@freeze_time(NOW)
def test_gap06_overview_tiles_equal_the_list_tabs(ctx: dict[str, Any]) -> None:
    c = ctx["client"]
    body = c.get(ctx["overview"]).json()
    assert body["as_of"] == TODAY.isoformat()
    assert [t["key"] for t in body["tiles"]] == [
        "draft",
        "awaiting_approval",
        "awaiting_payment",
        "overdue",
    ]
    for tile in body["tiles"]:
        assert tile["href"].endswith(f"/sales/invoices?tab={tile['key']}")
        listed = c.get(ctx["list"], {"tab": tile["key"], "page_size": 200}).json()
        assert listed["count"] == tile["count"], tile["key"]
        owed = tile["key"] in ("awaiting_payment", "overdue")
        total = sum(Decimal(r["amount_due" if owed else "total"]) for r in listed["results"])
        assert total == Decimal(tile["amount"]), tile["key"]
        tab = next(t for t in listed["tabs"] if t["key"] == tile["key"])
        assert (tab["count"], tab["amount"]) == (tile["count"], tile["amount"])
    assert sum(Decimal(b["amount"]) for b in body["aging"]) == Decimal(body["tiles"][2]["amount"])
    assert body["top_customers"][0]["name"] == "ON Customer Ltd"
    assert {q["key"] for q in body["quotes"]} >= {"draft", "sent", "accepted"}


@freeze_time(NOW)
def test_sections_answer_one_card(ctx: dict[str, Any]) -> None:
    c = ctx["client"]
    for section, key in (
        ("tiles", "tiles"),
        ("aging", "aging"),
        ("customers", "top_customers"),
        ("quotes", "quotes"),
    ):
        body = c.get(ctx["overview"], {"section": section}).json()
        assert set(body) == {"as_of", key}, section
    refused = c.get(ctx["overview"], {"section": "weather"})
    assert (refused.status_code, refused.json()["code"]) == (400, "sales.overview.bad_section")


@freeze_time(NOW)
def test_invoice_list_tabs(ctx: dict[str, Any]) -> None:
    c = ctx["client"]
    listed = c.get(ctx["list"]).json()
    assert listed["tab"] == "all" and listed["show_voided"] is False
    assert [t["key"] for t in listed["tabs"]] == list(EXPECTED_TABS)
    assert {t["key"]: (t["count"], t["amount"]) for t in listed["tabs"]} == EXPECTED_TABS
    assert all(r["status"] != "void" for r in listed["results"])
    voided = c.get(ctx["list"], {"show_voided": "1"}).json()
    assert voided["count"] == 10 and any(r["status"] == "void" for r in voided["results"])
    overdue = c.get(ctx["list"], {"tab": "overdue", "sort": "-amount_due"}).json()
    assert [r["amount_due"] for r in overdue["results"]] == ["2000.00", "452.00", "226.00"]
    assert all(r["overdue"] for r in overdue["results"])
    revised = next(r for r in listed["results"] if r["id"] == str(ctx["invoices"]["p5"].public_id))
    assert revised["revised"] is True and revised["number_display"].endswith("-1")
    assert (revised["total"], revised["amount_due"]) == ("1017.00", "1017.00")
    notes = c.get(ctx["list"], {"tab": "credit_notes"}).json()
    assert notes["count"] == 2 and {r["kind"] for r in notes["results"]} == {"credit_note"}
    paged = c.get(ctx["list"], {"page_size": 4, "page": 3}).json()
    assert (paged["pages"], len(paged["results"])) == (3, 1)
    for params, code in (
        ({"tab": "later"}, "sales.list.bad_tab"),
        ({"sort": "colour"}, "sales.list.bad_sort"),
        ({"date_from": "30/09/2026"}, "sales.list.bad_date"),
        ({"amount_min": "lots"}, "sales.list.bad_amount"),
    ):
        refused = c.get(ctx["list"], params)
        assert (refused.status_code, refused.json()["code"]) == (400, code), params


@freeze_time(NOW)
def test_bulk_job_endpoints(ctx: dict[str, Any], sent: list[dict[str, Any]]) -> None:
    c = ctx["client"]
    chosen = [str(ctx["invoices"][k].public_id) for k in ("p1", "p5", "draft_a")]
    started = c.post(
        f"{ctx['list']}/bulk",
        {"action": "export", "invoices": chosen},
        content_type="application/json",
    )
    assert started.status_code == 202
    job = started.json()
    assert (job["status"], job["total"], job["file"]) == ("queued", 3, None)
    assert [r["outcome"] for r in job["rows"]] == ["pending"] * 3
    url = f"{ctx['list']}/bulk/{job['id']}"
    assert c.get(f"{url}/file").status_code == 409
    [message] = [m for m in sent if m["task"] == JOB]
    deliver(run_sales_bulk_job, message)
    done = c.get(url).json()
    assert done["status"] == "completed" and done["counts"]["succeeded"] == 3
    assert done["rows"][1]["label"].endswith("-1")  # the revised invoice's current number
    csv = c.get(done["file"])
    assert csv.status_code == 200 and csv["Content-Type"].startswith("text/csv")
    assert "1017.00" in csv.content.decode("utf-8-sig")
    assert c.get(done["results"]).status_code == 200
    bad = c.post(
        f"{ctx['list']}/bulk", {"action": "send", "invoices": []}, content_type="application/json"
    )
    assert bad.status_code == 400
    employee = User.objects.create_user("emp@refined.ca", name="Emp")
    OrganisationMember.objects.create(organisation=ctx["org"], user=employee, role="employee")
    partner = User.objects.create_user("lee@refined.ca", name="Lee")
    OrganisationMember.objects.create(organisation=ctx["org"], user=partner, role="owner")
    colleague = Client()
    colleague.force_login(partner)
    assert colleague.get(url).status_code == 404  # someone else's job
    other = Client()
    other.force_login(employee)
    denied = other.post(
        f"{ctx['list']}/bulk",
        {"action": "approve", "invoices": chosen},
        content_type="application/json",
    )
    assert denied.status_code == 403


def test_openapi_sweep_and_permission_check(ctx: dict[str, Any]) -> None:
    schema = StringIO()
    call_command("spectacular", "--format", "openapi-json", stdout=schema)
    text = schema.getvalue()
    for path in ("/sales/overview", "/invoices/bulk", "/invoices/bulk/{job_id}/file"):
        assert path in text, path
    for operation in ("sales_overview", "invoices_list", "invoices_bulk_create"):
        assert f'"{operation}"' in text, operation
    call_command("tenant_sweep", stdout=StringIO())
    call_command("permission_check", stdout=StringIO())
