"""T-05H-T09 — console support queue and SLA dashboard: every ticket with its SLA timers, a
breaching ticket flagged ``breached`` (shown red) and listed first, filters, acknowledge from the
queue (clock stops, label on the issue, audited), KPIs computed; platform permission only."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.utils import timezone

from numo9.audit.models import AuditEvent
from numo9.support.models import Kind, Severity, Source, Status, SupportRequest
from numo9.support.sla import ET
from numo9.support.tracker import memory_tracker
from tests.support_helpers import report, reporter, reset_tracker
from tests.test_platform_lists import staff

pytestmark = pytest.mark.django_db
QUEUE = "/api/v1/platform/support/requests"
DASHBOARD = "/api/v1/platform/support/dashboard"


@pytest.fixture(autouse=True)
def _tracker() -> Any:
    reset_tracker()
    yield
    reset_tracker()


def ticket(title: str, severity: str, reported: dt.datetime, **fields: Any) -> SupportRequest:
    return SupportRequest.objects.create(
        source=Source.GITHUB,
        kind=fields.pop("kind", Kind.DEFECT),
        severity=severity,
        title=title,
        reported_at=reported,
        **fields,
    )


def test_breaching_ticket_first_and_flagged() -> None:
    now = timezone.now()
    late = ticket("Old, never acknowledged", Severity.SEV_3, now - dt.timedelta(days=10))
    fresh = ticket("Just in", Severity.SEV_4, now - dt.timedelta(minutes=5))
    done = ticket(
        "Closed in time",
        Severity.SEV_3,
        now - dt.timedelta(days=10),
        status=Status.CLOSED,
        acknowledged_at=now - dt.timedelta(days=10) + dt.timedelta(minutes=30),
        resolved_at=now - dt.timedelta(days=9),
    )
    browser = staff("platform_support")

    rows = browser.get(QUEUE).json()["requests"]

    assert [r["number"] for r in rows][0] == late.pk
    by_number = {r["number"]: r for r in rows}
    assert by_number[late.pk]["sla"]["state"] == "breached"
    assert by_number[late.pk]["sla"]["clocks"]["acknowledge"]["state"] == "breached"
    assert by_number[fresh.pk]["sla"]["state"] in ("on_track", "at_risk")
    assert by_number[done.pk]["sla"]["state"] == "met"
    only_open = browser.get(QUEUE, {"open": "1"}).json()["requests"]
    assert done.pk not in [r["number"] for r in only_open]
    breached = browser.get(QUEUE, {"state": "breached"}).json()["requests"]
    assert [r["number"] for r in breached] == [late.pk]
    assert [r["number"] for r in browser.get(QUEUE, {"severity": "sev-4"}).json()["requests"]] == [
        fresh.pk
    ]
    assert [r["number"] for r in browser.get(QUEUE, {"q": f"#{fresh.pk}"}).json()["requests"]] == [
        fresh.pk
    ]


def test_acknowledge_stops_the_clock_and_labels_the_issue(
    django_capture_on_commit_callbacks: Any,
) -> None:
    browser, _, organisation = reporter()
    report(browser, organisation)
    item = SupportRequest.objects.get()
    support = staff("platform_support")

    with django_capture_on_commit_callbacks(execute=True):
        answer = support.post(f"{QUEUE}/{item.public_id}/acknowledge")

    assert answer.status_code == 200, answer.content
    body = answer.json()
    assert body["status"] == "acknowledged" and body["acknowledged_at"]
    assert body["sla"]["clocks"]["acknowledge"]["state"] == "met"
    assert "status/acknowledged" in memory_tracker().issues[0].labels
    assert AuditEvent.platform_events.filter(action="support.request.acknowledged").count() == 1
    support.post(f"{QUEUE}/{item.public_id}/acknowledge")  # idempotent
    assert AuditEvent.platform_events.filter(action="support.request.acknowledged").count() == 1


def test_dashboard_kpis() -> None:
    monday = dt.datetime(2026, 11, 9, 10, tzinfo=ET)
    now = dt.datetime(2026, 11, 20, 12, tzinfo=ET)
    # Acknowledged in 1 business hour, resolved in 16 business hours (in time for Sev-2).
    ticket(
        "A",
        Severity.SEV_2,
        monday,
        module="payroll",
        acknowledged_at=monday + dt.timedelta(hours=1),
        resolved_at=dt.datetime(2026, 11, 11, 10, tzinfo=ET),
        status=Status.CLOSED,
    )
    # Acknowledged late (next day 11:00 = 9 business hours).
    ticket(
        "B",
        Severity.SEV_3,
        monday,
        module="payroll",
        acknowledged_at=dt.datetime(2026, 11, 10, 11, tzinfo=ET),
        status=Status.IN_PROGRESS,
    )
    # Never acknowledged — breached.
    ticket("C", Severity.SEV_1, monday, module="sales")
    # Outside the period.
    ticket("Old", Severity.SEV_4, monday - dt.timedelta(days=60), status=Status.CLOSED)

    from numo9.support.queue import kpis

    found = kpis(now - dt.timedelta(days=30), now)

    assert found["received"] == 3
    assert found["open"] == 2
    assert found["open_by_severity"] == {"sev-1": 1, "sev-2": 0, "sev-3": 1, "sev-4": 0}
    assert found["breached"] == 2  # B's acknowledgement was late; C never acknowledged
    assert found["acknowledge"] == {
        "due": 3,
        "on_time": 1,
        "compliance": round(1 / 3, 4),
        "median_business_hours": 5.0,  # median of 1 and 9
    }
    assert found["resolve"]["due"] == 2  # A (met) and C (Sev-1, overdue)
    assert found["resolve"]["on_time"] == 1
    assert found["by_module"][0] == {"module": "payroll", "count": 2}


def test_dashboard_api_and_permissions() -> None:
    ticket("X", Severity.SEV_3, timezone.now())
    body = staff("platform_support").get(DASHBOARD, {"days": "7"}).json()
    assert body["received"] == 1 and body["open_by_severity"]["sev-3"] == 1
    browser, _, _ = reporter("someone@example.com")
    assert browser.get(QUEUE).status_code in (403, 404)
    assert browser.get(DASHBOARD).status_code in (403, 404)
    assert staff("content_editor").get(QUEUE).status_code == 403
