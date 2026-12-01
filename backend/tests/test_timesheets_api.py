"""J-02-T07 — timesheets API: /api/v1/o/<org>/time-entries and /timer; feature keys
accounting.project_time.* (the plan's projects.time). Acceptance: the tenant sweep passes for every
route. Also: rows scoped to the person, durations, the cell, the workflow (bulk approve, reject
reasons, self-approval refused), timer, options, people's rates, the 402 naming Accounting, the
approvals inbox, the project P&L's time at cost (approved time recorded once) and OpenAPI."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from rest_framework.test import APIClient

from numo9.accounts.models import User
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.tenancy.sweep import run_sweep
from numo9.timesheets.models import PersonRate, TimeEntry, TimeEntryStatus
from tests.entitlement_helpers import package, subscribe
from tests.project_helpers import project, task
from tests.timesheet_helpers import books, entry

pytestmark = pytest.mark.django_db


def browser(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


def call(client: Client, method: str, url: str, data: Any = None, **query: Any) -> Any:
    if method == "get":
        return client.get(url, query)
    return getattr(client, method)(url, data or {}, content_type="application/json")


@pytest.fixture
def ctx() -> dict[str, Any]:
    ctx = books()
    org = ctx["org"]
    base = f"/api/v1/o/{org.public_id}"
    ctx.update(
        base=base,
        entries=f"{base}/time-entries",
        owner_c=browser(ctx["owner"]),
        alex_c=browser(ctx["alex"]),
        jo_c=browser(ctx["jo"]),
        demo=task(ctx["reno"], "Demolition", rate=Decimal("95")),
    )
    with org_context(org):
        PersonRate(organisation=org, user=ctx["alex"], cost_rate=Decimal("40")).save()
    return ctx


def make(ctx: dict[str, Any], client: Client, **body: Any) -> Any:
    payload = {"project": str(ctx["reno"].public_id), "date": "2026-11-23", **body}
    return call(client, "post", ctx["entries"], payload)


def test_both_durations_store_90_minutes(ctx: dict[str, Any]) -> None:
    for text in ("1:30", "1.5"):
        made = make(ctx, ctx["alex_c"], duration=text, task=str(ctx["demo"].public_id))
        assert made.status_code == 201, made.content
        body = made.json()
        assert body["minutes"] == 90 and body["duration"] == "1:30"
        assert body["rate"] == "95.00" and body["rate_source"] == "task"
        assert body["amount"] == "142.50" and body["cost"] == "60.00"
    bad = make(ctx, ctx["alex_c"], duration="soon")
    assert bad.status_code == 400 and "duration" in bad.json()


def test_rows_are_scoped_to_the_person(ctx: dict[str, Any]) -> None:
    mine = make(ctx, ctx["alex_c"], minutes=60).json()
    theirs = make(ctx, ctx["jo_c"], minutes=30).json()
    listed = call(ctx["alex_c"], "get", ctx["entries"]).json()
    assert [e["id"] for e in listed["results"]] == [mine["id"]]
    assert listed["can_view_all"] is False and listed["totals"]["minutes"] == 60
    assert call(ctx["alex_c"], "get", f"{ctx['entries']}/{theirs['id']}").status_code == 404
    everyone = call(ctx["owner_c"], "get", ctx["entries"]).json()
    assert everyone["count"] == 2 and everyone["counts"]["draft"] == 2
    only_jo = call(ctx["owner_c"], "get", ctx["entries"], user=str(ctx["jo"].public_id)).json()
    assert [e["id"] for e in only_jo["results"]] == [theirs["id"]]


def test_someone_elses_time_needs_manage(ctx: dict[str, Any]) -> None:
    refused = make(ctx, ctx["alex_c"], minutes=60, user=str(ctx["jo"].public_id))
    assert refused.status_code == 403
    made = make(ctx, ctx["owner_c"], minutes=60, user=str(ctx["jo"].public_id))
    assert made.status_code == 201 and made.json()["user"]["name"] == "Jo Tremblay"


def test_refusals(ctx: dict[str, Any]) -> None:
    make(ctx, ctx["alex_c"], minutes=23 * 60)
    over = make(ctx, ctx["alex_c"], minutes=120)
    assert over.status_code == 400
    assert over.json()["minutes"][0].startswith("Monday, Nov 23 would reach 25:00")
    other = Organisation.objects.create(name="Elsewhere")
    theirs = project(other, "THEIRS")
    unknown = make(ctx, ctx["alex_c"], minutes=60, project=str(theirs.public_id))
    assert unknown.status_code == 400 and "project" in unknown.json()


def test_edit_and_delete_only_while_editable(ctx: dict[str, Any]) -> None:
    made = make(ctx, ctx["alex_c"], minutes=60).json()
    url = f"{ctx['entries']}/{made['id']}"
    changed = call(ctx["alex_c"], "patch", url, {"duration": "2h", "notes": "Tear-out"})
    assert changed.status_code == 200 and changed.json()["minutes"] == 120
    submitted = call(ctx["alex_c"], "post", f"{ctx['entries']}/submit", {"ids": [made["id"]]})
    assert submitted.status_code == 200 and submitted.json()["submitted"] == 1
    locked = call(ctx["alex_c"], "patch", url, {"minutes": 30})
    assert locked.status_code == 400 and "waiting for approval" in str(locked.json())
    assert call(ctx["alex_c"], "delete", url).status_code == 400
    assert call(ctx["jo_c"], "delete", url).status_code == 404  # not hers to see


def test_cell_sets_the_days_total(ctx: dict[str, Any]) -> None:
    cell = f"{ctx['entries']}/cell"
    body = {
        "project": str(ctx["reno"].public_id),
        "task": str(ctx["demo"].public_id),
        "date": "2026-11-24",
        "billable": True,
    }
    first = call(ctx["alex_c"], "put", cell, {**body, "duration": "1.5"})
    assert first.status_code == 200 and first.json()["minutes"] == 90
    second = call(ctx["alex_c"], "put", cell, {**body, "duration": "1:30"})
    assert second.json()["minutes"] == 90 and len(second.json()["entries"]) == 1
    raised = call(ctx["alex_c"], "put", cell, {**body, "duration": "3"})
    assert raised.json()["minutes"] == 180
    cleared = call(ctx["alex_c"], "put", cell, {**body, "minutes": 0})
    assert cleared.json() == {"minutes": 0, "entries": []}


def test_week_submit_bulk_approve_and_reject(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    for day in range(23, 28):
        for _ in range(10):
            entry(ctx["alex"], ctx["reno"], dt.date(2026, 11, day), 30, created_by=ctx["alex"])
    sent = call(
        ctx["alex_c"],
        "post",
        f"{ctx['entries']}/submit",
        {"date_from": "2026-11-23", "date_to": "2026-11-29"},
    )
    assert sent.json()["submitted"] == 50
    again = call(
        ctx["alex_c"],
        "post",
        f"{ctx['entries']}/submit",
        {"date_from": "2026-11-23", "date_to": "2026-11-29"},
    )
    assert again.status_code == 400 and again.json()["code"] == "timesheets.entry.already_submitted"
    page = call(ctx["owner_c"], "get", ctx["entries"], status="submitted", page_size=50).json()
    ids = [e["id"] for e in page["results"]]
    assert len(ids) == 50 and all(e["can_approve"] for e in page["results"])
    assert page["counts"]["submitted"] == 50 and page["count"] == 50
    approved = call(ctx["owner_c"], "post", f"{ctx['entries']}/approve", {"ids": ids})
    assert approved.status_code == 200 and approved.json()["approved"] == 50
    chips = call(ctx["owner_c"], "get", ctx["entries"], status="submitted").json()
    assert chips["count"] == 0 and chips["counts"]["approved"] == 50  # counts ignore the status
    with org_context(org):
        assert TimeEntry.objects.filter(status=TimeEntryStatus.APPROVED).count() == 50
    # Recorded once: approving again changes nothing.
    twice = call(ctx["owner_c"], "post", f"{ctx['entries']}/approve", {"ids": ids[:1]})
    assert twice.status_code == 400 and twice.json()["code"] == "timesheets.entry.already_approved"
    # Unapprove one, edit is possible again.
    undone = call(ctx["owner_c"], "post", f"{ctx['entries']}/unapprove", {"ids": ids[:1]})
    assert undone.json()["unapproved"] == 1


def test_reject_with_per_row_reasons_and_self_approval(ctx: dict[str, Any]) -> None:
    one = make(ctx, ctx["alex_c"], minutes=30).json()
    own = make(ctx, ctx["owner_c"], minutes=30).json()
    call(ctx["alex_c"], "post", f"{ctx['entries']}/submit", {"ids": [one["id"]]})
    call(ctx["owner_c"], "post", f"{ctx['entries']}/submit", {"ids": [own["id"]]})
    mine = call(ctx["owner_c"], "post", f"{ctx['entries']}/approve", {"ids": [own["id"]]})
    assert mine.status_code == 400 and mine.json()["code"] == "timesheets.entry.self_approval"
    listed = call(ctx["owner_c"], "get", ctx["entries"], status="submitted").json()["results"]
    assert {e["id"]: e["blocked"] for e in listed} == {one["id"]: None, own["id"]: "self"}
    no_reason = call(ctx["owner_c"], "post", f"{ctx['entries']}/reject", {"ids": [one["id"]]})
    assert no_reason.json()["code"] == "timesheets.entry.reason_required"
    rejected = call(
        ctx["owner_c"],
        "post",
        f"{ctx['entries']}/reject",
        {"ids": [one["id"]], "reasons": {one["id"]: "Wrong day"}},
    )
    assert rejected.json()["entries"][0]["rejection_reason"] == "Wrong day"
    assert (
        call(ctx["alex_c"], "post", f"{ctx['entries']}/approve", {"ids": [one["id"]]}).status_code
        == 403
    )


def test_timer(ctx: dict[str, Any]) -> None:
    timer = f"{ctx['base']}/timer"
    assert call(ctx["alex_c"], "get", timer).json() == {"timer": None}
    started = call(
        ctx["alex_c"],
        "post",
        f"{timer}/start",
        {"project": str(ctx["reno"].public_id), "time_zone": "America/Vancouver"},
    )
    assert started.status_code == 201, started.content
    state = call(ctx["alex_c"], "get", timer).json()["timer"]
    assert state["project"]["code"] == "RENO-24" and state["time_zone"] == "America/Vancouver"
    second = call(ctx["alex_c"], "post", f"{timer}/start", {"project": str(ctx["reno"].public_id)})
    assert len(second.json()["stopped"]) == 1  # the first one stopped
    stopped = call(ctx["alex_c"], "post", f"{timer}/stop", {"duration": "0:45"})
    assert stopped.json()["entries"][0]["minutes"] == 45
    assert call(ctx["alex_c"], "post", f"{timer}/stop", {}).status_code == 400
    call(ctx["alex_c"], "post", f"{timer}/start", {"project": str(ctx["reno"].public_id)})
    assert call(ctx["alex_c"], "delete", timer).status_code == 204
    assert call(ctx["alex_c"], "delete", timer).status_code == 404


def test_options_and_rates(ctx: dict[str, Any]) -> None:
    options = call(ctx["alex_c"], "get", f"{ctx['entries']}/options").json()
    assert [p["code"] for p in options["projects"]] == ["RENO-24"]
    assert options["projects"][0]["tasks"] == [
        {"id": str(ctx["demo"].public_id), "name": "Demolition"}
    ]
    assert options["people"] == []
    rates = f"{ctx['base']}/time-rates"
    assert call(ctx["alex_c"], "get", rates).status_code == 403
    listed = call(ctx["owner_c"], "get", rates).json()["results"]
    assert {r["user"]["name"]: r["cost_rate"] for r in listed}["Alex Morin"] == "40.00"
    put = call(
        ctx["owner_c"], "put", f"{rates}/{ctx['jo'].public_id}", {"rate": "85", "cost_rate": "35"}
    )
    assert put.status_code == 200 and put.json()["rate"] == "85.00"
    jo = make(ctx, ctx["jo_c"], minutes=60).json()
    assert jo["rate"] == "85.00" and jo["rate_source"] == "person"
    other = User.objects.create_user("x@else.ca", name="X")
    assert (
        call(ctx["owner_c"], "put", f"{rates}/{other.public_id}", {"rate": "1"}).status_code == 404
    )


def test_project_time_cost_counts_approved_time_once(ctx: dict[str, Any]) -> None:
    made = make(ctx, ctx["alex_c"], duration="3").json()  # 3 h × 40.00 cost
    call(ctx["alex_c"], "post", f"{ctx['entries']}/submit", {"ids": [made["id"]]})
    pnl = f"{ctx['base']}/projects/{ctx['reno'].public_id}/pnl"
    assert call(ctx["owner_c"], "get", pnl).json()["life"]["time_cost"] == "0.00"
    call(ctx["owner_c"], "post", f"{ctx['entries']}/approve", {"ids": [made["id"]]})
    call(ctx["owner_c"], "post", f"{ctx['entries']}/approve", {"ids": [made["id"]]})
    body = call(ctx["owner_c"], "get", pnl).json()
    assert body["life"]["time_cost"] == "120.00" and body["time_cost_available"] is True


def test_approvals_inbox_lists_submitted_weeks(ctx: dict[str, Any]) -> None:
    made = make(ctx, ctx["alex_c"], minutes=90, task=str(ctx["demo"].public_id)).json()
    call(ctx["alex_c"], "post", f"{ctx['entries']}/submit", {"ids": [made["id"]]})
    inbox = call(ctx["owner_c"], "get", f"{ctx['base']}/approvals").json()
    [item] = [i for i in inbox["results"] if i["kind"] == "time"]
    assert item["title"] == "Alex Morin" and item["amount"] == "142.50"
    assert item["can_approve"] is True and "time-approvals" in item["url"]
    own = call(ctx["alex_c"], "get", f"{ctx['base']}/approvals").json()
    assert [i["blocked"] for i in own["results"] if i["kind"] == "time"] == ["self"]


@pytest.fixture
def owner_api(ctx: dict[str, Any]) -> APIClient:
    client = APIClient()
    client.force_authenticate(ctx["owner"])
    return client


def test_without_accounting_the_402_names_accounting(
    ctx: dict[str, Any], owner_api: APIClient
) -> None:
    package("starter", ["accounting"], "Starter")
    subscribe(ctx["org"], package("tax_only", ["tax"], "Tax only"))
    for response in (
        owner_api.get(ctx["entries"]),
        owner_api.get(f"{ctx['base']}/timer"),
        owner_api.post(f"{ctx['entries']}/approve", {"ids": []}, format="json"),
    ):
        assert response.status_code == 402
        assert response.data["product"] == "accounting"


def test_accounting_package_uses_timesheets(ctx: dict[str, Any], owner_api: APIClient) -> None:
    subscribe(ctx["org"], package("starter", ["accounting"], "Starter"))
    assert owner_api.get(ctx["entries"]).status_code == 200


def test_in_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["owner_c"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in (
        "time-entries",
        "time-entries/{public_id}",
        "time-entries/cell",
        "time-entries/options",
        "time-entries/submit",
        "time-entries/approve",
        "time-entries/reject",
        "time-entries/unapprove",
        "timer",
        "timer/start",
        "timer/stop",
        "time-rates",
        "time-rates/{user_public_id}",
    ):
        assert f"/api/v1/o/{{org}}/{route}" in paths


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.timesheets_sweep_urls")
    assert len(results) == 13
    assert [r.problems for r in results if not r.ok] == []
