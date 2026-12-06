"""W-01-T37 — ``manage.py webhook_backlog`` (runbook "Webhook backlog"): undispatched outbox
events and, per endpoint, scheduled / overdue deliveries with the oldest overdue age; exit 2
beyond the alert threshold."""

from __future__ import annotations

import datetime as dt
import io
import json

import pytest
from django.core.management import call_command
from freezegun import freeze_time

from numo9.public_api import delivery
from numo9.public_api.delivery import deliver_due, fan_out
from tests.public_api_helpers import org_and_owner
from tests.test_public_api_webhook_delivery import T0, Sink, endpoint, event

pytestmark = pytest.mark.django_db


def test_backlog_report_and_alert(monkeypatch: pytest.MonkeyPatch) -> None:
    sink = Sink()
    sink.statuses = [500] * 10
    monkeypatch.setattr(delivery, "TRANSPORT", [sink])
    org, _ = org_and_owner()
    hook = endpoint(org, ["invoice.posted"])
    event(org, "invoice.posted", 1)
    event(org, "invoice.posted", 2)
    with freeze_time(T0):
        out = io.StringIO()
        call_command("webhook_backlog", "--json", stdout=out)
    before = json.loads(out.getvalue())
    assert before["undispatched_events"] == 2 and before["endpoints"] == []
    fan_out(now=T0)
    deliver_due(org, now=T0)  # event 1 fails → retry in 1 min; event 2 also attempted and fails
    later = T0 + dt.timedelta(minutes=45)
    with freeze_time(later):
        out = io.StringIO()
        with pytest.raises(SystemExit) as stopped:
            call_command("webhook_backlog", "--json", "--org", str(org.public_id), stdout=out)
    assert stopped.value.code == 2
    report = json.loads(out.getvalue())
    (row,) = report["endpoints"]
    assert row["endpoint"] == str(hook.public_id)
    assert row["scheduled"] == 2 and row["overdue"] == 2
    assert row["oldest_overdue_minutes"] == 44.0
    assert row["failure_count"] == 2
    with freeze_time(T0 + dt.timedelta(minutes=5)):
        out = io.StringIO()
        call_command("webhook_backlog", stdout=out)  # under the threshold: no exit
    assert "overdue=2" in out.getvalue()
