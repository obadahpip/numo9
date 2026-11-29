"""D-07-T09 — the reminders and statement-runs API: schedule CRUD with the step editor's rules (a
step keeps its id — and its log — when moved away and back), the preview with a real invoice or
sample figures, an invoice's reminders with pause and dispute, the log; bulk statement runs
(create with a preview, send); a contact's credit hold through the contacts API; the routes are in
the OpenAPI schema and the tenant sweep and permission check pass."""

from __future__ import annotations

import datetime as dt
from io import StringIO
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from django.core.management import call_command
from django.test import Client
from freezegun import freeze_time

from numo9.sales.reminder_runs import run_reminders
from tests.reminder_helpers import invoice, reminder_books

pytestmark = pytest.mark.django_db
TORONTO = ZoneInfo("America/Toronto")
DUE = dt.date(2026, 7, 15)


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = reminder_books()
    books["org"].time_zone = "America/Toronto"
    books["org"].save()
    client = Client()
    client.force_login(books["owner"])
    books["client"] = client
    books["base"] = f"/api/v1/o/{books['org'].public_id}"
    return books


def get(ctx: dict[str, Any], path: str, **params: Any) -> Any:
    return ctx["client"].get(f"{ctx['base']}/{path}", params)


def send(ctx: dict[str, Any], verb: str, path: str, data: Any = None) -> Any:
    method = getattr(ctx["client"], verb)
    return method(f"{ctx['base']}/{path}", data or {}, content_type="application/json")


def default(ctx: dict[str, Any]) -> dict[str, Any]:
    answer = get(ctx, "reminders/schedules")
    assert answer.status_code == 200, answer.content
    body = answer.json()
    assert "invoice_reminder_final" in body["options"]["templates"]
    (schedule,) = body["results"]
    return dict(schedule)


def test_schedule_steps_edit_keeps_ids(ctx: dict[str, Any]) -> None:
    schedule = default(ctx)
    assert schedule["is_active"] is False  # seeded off: nothing reaches customers until turned on
    assert [s["offset_days"] for s in schedule["steps"]] == [-7, 0, 7, 14, 30]
    ids = {s["offset_days"]: s["id"] for s in schedule["steps"]}
    steps = [s for s in schedule["steps"] if s["offset_days"] != -7]
    steps.append({"offset_days": -3, "channel": "email", "min_amount": "5.00"})
    answer = send(
        ctx, "patch", f"reminders/schedules/{schedule['id']}", {"steps": steps, "name": "Firm"}
    )
    assert answer.status_code == 200, answer.content
    body = answer.json()
    assert body["name"] == "Firm"
    rows = {s["offset_days"]: s for s in body["steps"]}
    assert sorted(rows) == [-3, 0, 7, 14, 30]
    assert rows[-3]["template"] == "invoice_reminder_before_due"  # by the day, when not given
    assert rows[30]["escalation"] == ["notify_owner"]
    # −7 back (without its id): the same step comes back, so its log still counts.
    again = [*body["steps"], {"offset_days": -7, "channel": "email"}]
    body = send(ctx, "patch", f"reminders/schedules/{schedule['id']}", {"steps": again}).json()
    assert {s["offset_days"]: s["id"] for s in body["steps"]}[-7] == ids[-7]


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"window_start": "17:00", "window_end": "09:00"}, "window_end"),
        ({"daily_cap_per_contact": 0}, "daily_cap_per_contact"),
        (
            {"steps": [{"offset_days": 3, "channel": "email"}, {"offset_days": 3}]},
            "steps",
        ),
        ({"steps": [{"offset_days": 400}]}, "steps"),
        ({"steps": [{"offset_days": 3, "escalation": ["call_them"]}]}, "steps"),
    ],
)
def test_schedule_validation(ctx: dict[str, Any], change: dict[str, Any], field: str) -> None:
    schedule = default(ctx)
    answer = send(ctx, "patch", f"reminders/schedules/{schedule['id']}", change)
    assert answer.status_code == 400 and field in answer.json(), answer.content


def test_create_and_delete_a_schedule(ctx: dict[str, Any]) -> None:
    first = default(ctx)
    made = send(ctx, "post", "reminders/schedules", {"name": "Gentle", "steps": []})
    assert made.status_code == 201, made.content
    other = made.json()
    assert other["is_default"] is False and other["steps"] == []
    refused = send(ctx, "delete", f"reminders/schedules/{first['id']}")
    assert refused.status_code == 400
    assert refused.json()["code"] == "sales.reminder.default_schedule"
    assert send(ctx, "delete", f"reminders/schedules/{other['id']}").status_code == 204
    assert len(get(ctx, "reminders/schedules").json()["results"]) == 1


def test_preview_with_a_real_invoice_or_sample(ctx: dict[str, Any]) -> None:
    sample = get(ctx, "reminders/preview", offset_days=-7).json()
    assert sample["sample"] is True and "INV-0001" in sample["subject"]
    inv = invoice(ctx, "100.00", due=DUE)
    real = get(ctx, "reminders/preview", offset_days=7, invoice=str(inv.public_id)).json()
    assert real["sample"] is False and real["template"] == "invoice_reminder_overdue"
    assert inv.number in real["subject"] and "$113.00 CAD" in real["text"]
    assert real["invoice"]["number"] == inv.number
    french = get(ctx, "reminders/preview", offset_days=0, language="fr-ca").json()
    assert french["language"] == "fr-ca" and "113,00" in french["text"]
    bad = get(ctx, "reminders/preview", template="nope")
    assert bad.status_code == 400


def test_invoice_reminders_pause_dispute_and_log(ctx: dict[str, Any]) -> None:
    inv = invoice(ctx, "100.00", due=DUE)
    path = f"invoices/{inv.public_id}"
    schedule = default(ctx)
    on = send(ctx, "patch", f"reminders/schedules/{schedule['id']}", {"is_active": True})
    assert on.status_code == 200 and on.json()["is_active"] is True
    with freeze_time(dt.datetime(2026, 7, 8, 10, 14, tzinfo=TORONTO)):
        run_reminders(ctx["org"])
        body = get(ctx, f"{path}/reminders").json()
    assert body["eligible"] is True and body["amount_due"] == "113.00"
    states = {s["offset_days"]: s["state"] for s in body["steps"]}
    assert states == {-7: "sent", 0: "upcoming", 7: "upcoming", 14: "upcoming", 30: "upcoming"}
    (entry,) = body["log"]
    assert (entry["status"], entry["recipients"]) == ("sent", ["ap@oncustomer.ca"])

    paused = send(ctx, "post", f"{path}/reminders/pause", {"paused": True}).json()
    assert (paused["paused"], paused["eligible"], paused["reason"]) == (True, False, "paused")
    refused = send(ctx, "post", f"{path}/dispute", {"disputed": True, "reason": " "})
    assert refused.status_code == 400
    assert refused.json()["code"] == "sales.dispute.reason_required"
    disputed = send(ctx, "post", f"{path}/dispute", {"disputed": True, "reason": "Short"}).json()
    assert (disputed["disputed"], disputed["dispute_reason"], disputed["reason"]) == (
        True,
        "Short",
        "disputed",
    )

    log = get(ctx, "reminders/log", invoice=str(inv.public_id)).json()
    assert log["count"] == 1 and log["results"][0]["invoice"]["number"] == inv.number
    assert get(ctx, "reminders/log", status="skipped").json()["count"] == 0


def test_statement_runs_create_preview_send(ctx: dict[str, Any], s3: str) -> None:
    invoice(ctx, "100.00", due=DUE)
    made = send(ctx, "post", "statement-runs", {"kind": "outstanding", "as_at": "2026-07-08"})
    assert made.status_code == 201, made.content
    run = made.json()
    assert run["status"] == "draft" and run["ready_count"] == 1
    (row,) = [r for r in run["preview"] if r["status"] == "ready"]
    assert row["amount_due"] == "113.00" and row["recipients"] == ["ap@oncustomer.ca"]
    sent = send(ctx, "post", f"statement-runs/{run['id']}/send")
    assert sent.status_code == 200, sent.content
    assert (sent.json()["status"], sent.json()["sent_count"]) == ("done", 1)
    again = send(ctx, "post", f"statement-runs/{run['id']}/send")
    assert again.status_code == 400 and again.json()["code"] == "contacts.run.not_draft"
    listed = get(ctx, "statement-runs").json()
    assert listed["count"] == 1 and listed["results"][0]["sent_count"] == 1
    bad = send(ctx, "post", "statement-runs", {"kind": "activity", "as_at": "2026-07-08"})
    assert bad.status_code == 400 and bad.json()["code"] == "contacts.run.period"


def test_credit_hold_through_the_contacts_api(ctx: dict[str, Any]) -> None:
    customer = ctx["customers"]["ON"]
    path = f"contacts/{customer.public_id}"
    held = send(ctx, "patch", path, {"credit_hold": True, "credit_hold_reason": "Cheque bounced"})
    assert held.status_code == 200, held.content
    body = held.json()
    assert body["credit_hold"] is True and body["credit_hold_reason"] == "Cheque bounced"
    assert body["credit_hold_since"]
    released = send(ctx, "patch", path, {"credit_hold": False}).json()
    assert (released["credit_hold"], released["credit_hold_reason"]) == (False, "")


def test_schema_sweep_and_permission_check(ctx: dict[str, Any]) -> None:
    schema = StringIO()
    call_command("spectacular", "--format", "openapi-json", stdout=schema)
    for path in (
        "reminders/schedules",
        "reminders/schedules/{public_id}",
        "reminders/preview",
        "reminders/log",
        "invoices/{public_id}/reminders",
        "invoices/{public_id}/reminders/pause",
        "invoices/{public_id}/dispute",
        "statement-runs",
        "statement-runs/{public_id}",
        "statement-runs/{public_id}/send",
    ):
        assert f"/api/v1/o/{{org}}/{path}" in schema.getvalue(), path
    call_command("tenant_sweep", stdout=StringIO())
    call_command("permission_check", stdout=StringIO())
    call_command("check_feature_keys", stdout=StringIO())
