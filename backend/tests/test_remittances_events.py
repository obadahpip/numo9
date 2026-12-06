"""N-07-T11 — calendar feed to the O-04 deadline calendar and the V-04 / K-05 deadlines (event
emitted).

Acceptance: event published (integration: posting a run creates the remittance and publishes
``payroll.remittance.deadline`` to the outbox and the O-04 hooks with O-04's natural key). Also:
a recalculation that changes nothing publishes nothing new; a status change and a payment
publish again with the new status; the K-05 deadlines widget lists the remittance with its
status.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from freezegun import freeze_time

from numo9.dashboard.deadlines import deadlines
from numo9.jobs.models import OutboxEvent
from numo9.payroll.posting import post
from numo9.remittances import events
from numo9.remittances.aggregation import refresh
from numo9.remittances.payments import mark_paid
from numo9.remittances.status import run_daily
from numo9.tenancy.context import org_context
from tests.loan_posting_helpers import chequing
from tests.payroll_run_helpers import PAY_DATE, approved_run, chart_org, payroll_team
from tests.remittance_helpers import profile

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx(django_capture_on_commit_callbacks: Any) -> Any:
    seen: list[dict[str, Any]] = []
    events.DEADLINE_HOOKS.append(lambda remittance, body: seen.append(body))
    with freeze_time("2026-12-06 17:00:00", tick=True):
        org = chart_org()
        team = payroll_team(org)
        profile(org, "regular")
        run = approved_run(org, team)
        with django_capture_on_commit_callbacks(execute=True):
            post(run, team["dana"])
    yield {"org": org, "team": team, "seen": seen}
    events.DEADLINE_HOOKS.pop()


def published(org: Any) -> list[OutboxEvent]:
    with org_context(org):
        return list(
            OutboxEvent.objects.filter(event_type="payroll.remittance.deadline").order_by("id")
        )


def test_posting_publishes_the_deadline(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    [event] = published(org)
    body = event.payload
    assert event.aggregate_type == "remittances.remittance"
    assert body["natural_key"].startswith(f"{org.public_id}:payroll_remittance:")
    assert body["natural_key"].endswith(":2026-12-01")
    assert {k: body[k] for k in ("type", "rp_account", "period_start", "period_end")} == {
        "type": "payroll_remittance",
        "rp_account": "123456782 RP 0001",
        "period_start": "2026-12-01",
        "period_end": "2026-12-31",
    }
    assert (body["due_date"], body["status"], body["calendar_status"]) == (
        "2027-01-15",
        "open",
        "upcoming",
    )
    assert (body["amount"], body["paid_amount"], body["balance"]) == ("1541.90", "0.00", "1541.90")
    assert body["href"] == f"/o/{org.public_id}/payroll/remittances/{body['remittance']}"
    assert ctx["seen"] and ctx["seen"][-1] == body  # the O-04 hook got it too


def test_no_change_no_new_event_then_status_and_payment(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    with freeze_time("2026-12-07 17:00:00", tick=True):
        refresh(org, PAY_DATE)
    assert len(published(org)) == 1
    with freeze_time("2027-01-05 17:00:00", tick=True):
        run_daily()  # December ended: due
    assert [e.payload["status"] for e in published(org)] == ["open", "due"]
    assert published(org)[-1].payload["calendar_status"] == "due_soon"
    with freeze_time("2027-01-12 17:00:00", tick=True):
        rem = refresh(org, PAY_DATE)
        assert rem is not None
        mark_paid(rem, "4418-0153", chequing(org))
    last = published(org)[-1].payload
    assert (last["status"], last["calendar_status"], last["balance"]) == ("paid", "paid", "0.00")


def test_k05_deadlines_widget_lists_the_remittance(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    body = deadlines(org, dt.date(2027, 1, 5))
    rows = [i for i in body["items"] if i["kind"] == "payroll_remittance"]
    assert len(rows) == 1
    assert {k: rows[0][k] for k in ("label", "due_date", "status", "days")} == {
        "label": "Payroll remittance 123456782 RP 0001",
        "due_date": "2027-01-15",
        "status": "due_soon",
        "days": 10,
    }
    overdue = [
        i
        for i in deadlines(org, dt.date(2027, 1, 18))["items"]
        if i["kind"] == "payroll_remittance"
    ]
    assert overdue[0]["status"] == "overdue"
