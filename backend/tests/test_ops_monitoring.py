"""S-04-T12 — "Operations › Monitoring": Alertmanager notifications become incidents; the console
API returns SLO tiles from Prometheus, open alerts, incidents, top errors and the latency series.
Prometheus is stubbed (httpx mocked) — the production stack doesn't exist yet."""

from __future__ import annotations

import datetime as dt
import json
from typing import Any
from unittest import mock

import httpx
import pytest
from django.test import Client, override_settings
from rest_framework.test import APIClient

from numo9.accounts.models import User
from numo9.ops import monitoring
from numo9.ops.models import Incident, IncidentStatus

pytestmark = pytest.mark.django_db
TOKEN = "alert-" + "w" * 24  # a test placeholder
URL = "/api/v1/platform/ops/monitoring"


def _alert(status: str = "firing", **labels: str) -> dict[str, Any]:
    return {
        "status": status,
        "fingerprint": labels.pop("fingerprint", "f1a2b3c4d5e6"),
        "labels": {
            "alertname": "NUMO9ApiLatencyHigh",
            "severity": "warning",
            "service": "api",
            "runbook": "RB-04",
            "runbook_url": "https://github.com/obadahpip/numo9/blob/main/docs/operations/alerts.md#rb-04",
            **labels,
        },
        "annotations": {
            "summary": "API p95 latency above 800 ms",
            "metric": "API request duration p95",
            "threshold": "> 0.8 s",
            "duration": "10m",
        },
        "startsAt": "2026-12-07T10:00:00Z",
        "endsAt": "2026-12-07T10:30:00Z" if status == "resolved" else "0001-01-01T00:00:00Z",
    }


def _post(payload: dict[str, Any], token: str = TOKEN) -> Any:
    with override_settings(NUMO9_ALERT_WEBHOOK_TOKEN=TOKEN):
        return Client().post(
            "/webhooks/alertmanager",
            data=json.dumps(payload),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )


# ---- webhook -------------------------------------------------------------------------------------


def test_webhook_needs_the_token() -> None:
    assert _post({"alerts": [_alert()]}, token="wrong-" + "x").status_code == 404
    with override_settings(NUMO9_ALERT_WEBHOOK_TOKEN=""):
        response = Client().post(
            "/webhooks/alertmanager", data="{}", content_type="application/json"
        )
    assert response.status_code == 404
    assert Incident.objects.count() == 0


def test_firing_then_resolved_is_one_incident() -> None:
    assert _post({"alerts": [_alert()]}).json() == {"recorded": 1}
    incident = Incident.objects.get()
    assert incident.status == IncidentStatus.FIRING
    assert incident.alertname == "NUMO9ApiLatencyHigh"
    assert (incident.metric, incident.threshold, incident.duration) == (
        "API request duration p95",
        "> 0.8 s",
        "10m",
    )
    assert incident.runbook == "RB-04" and incident.runbook_url.endswith("#rb-04")
    assert incident.ended_at is None

    _post({"alerts": [_alert()]})  # repeat notification
    _post({"alerts": [_alert("resolved")]})

    incident = Incident.objects.get()
    assert incident.status == IncidentStatus.RESOLVED
    assert incident.ended_at == dt.datetime(2026, 12, 7, 10, 30, tzinfo=dt.UTC)
    assert incident.notifications == 3


def test_watchdog_and_malformed_payloads_are_not_recorded() -> None:
    assert _post({"alerts": [_alert(alertname="NUMO9Watchdog")]}).json() == {"recorded": 0}
    with override_settings(NUMO9_ALERT_WEBHOOK_TOKEN=TOKEN):
        bad = Client().post(
            "/webhooks/alertmanager",
            data="not json",
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {TOKEN}",
        )
    assert bad.status_code == 400
    assert Incident.objects.count() == 0


# ---- status --------------------------------------------------------------------------------------


def _prometheus(values: dict[str, float], fail: bool = False) -> Any:
    def get(url: str, params: dict[str, Any], timeout: float) -> httpx.Response:
        request = httpx.Request("GET", url)
        if fail:
            raise httpx.ConnectError("refused", request=request)
        query = params["query"]
        data: dict[str, Any]
        if url.endswith("/query_range"):
            data = {
                "result": [{"metric": {}, "values": [[1765000000, "0.42"], [1765000900, "NaN"]]}]
            }
        elif query.startswith("topk"):
            data = {"result": [{"metric": {"view": "report-run"}, "value": [1765000000, "4"]}]}
        else:
            tile = next(t for t in monitoring.TILES if t.query == query)
            value = values.get(tile.key)
            data = {"result": [] if value is None else [{"metric": {}, "value": [0, str(value)]}]}
        return httpx.Response(200, json={"status": "success", "data": data}, request=request)

    return mock.patch("httpx.get", side_effect=get)


@override_settings(NUMO9_PROMETHEUS_URL="http://prometheus:9090")
def test_status_tiles_states_top_errors_latency_and_alerts() -> None:
    _post({"alerts": [_alert()]})
    _post({"alerts": [_alert("resolved", fingerprint="old", alertname="NUMO9QueueLagHigh")]})
    values = {"availability": 0.999, "error_rate": 0.02, "api_p95": 0.5, "report_p95": 3.4}
    with _prometheus(values):
        data = monitoring.status()

    tiles = {t["key"]: t for t in data["tiles"]}
    assert tiles["availability"]["state"] == "ok"
    assert tiles["error_rate"]["state"] == "breach"  # 2 % > 1 %
    assert tiles["api_p95"]["state"] == "ok"
    assert tiles["report_p95"]["state"] == "breach"  # 3.4 s > 3 s
    assert tiles["dashboard_p95"] == {**tiles["dashboard_p95"], "value": None, "state": "unknown"}
    assert [t["key"] for t in data["tiles"]] == [
        "availability", "error_rate", "api_p95", "report_p95", "dashboard_p95", "queue_lag",
    ]  # fmt: skip
    assert data["prometheus"] == {"configured": True, "reachable": True}
    assert data["top_errors"] == [{"view": "report-run", "count": 4.0}]
    assert [p["value"] for p in data["latency"]] == [0.42, None]  # NaN → gap
    assert [a["alertname"] for a in data["alerts"]] == ["NUMO9ApiLatencyHigh"]
    assert len(data["incidents"]) == 2


@override_settings(NUMO9_PROMETHEUS_URL="http://prometheus:9090")
def test_prometheus_down_gives_unknown_tiles_not_an_error() -> None:
    with _prometheus({}, fail=True) as get:
        data = monitoring.status()
    assert get.call_count == 1  # gives up after the first refusal
    assert {t["state"] for t in data["tiles"]} == {"unknown"}
    assert data["prometheus"]["reachable"] is False
    assert data["top_errors"] == [] and data["latency"] == []


def test_not_configured_is_unknown() -> None:
    with override_settings(NUMO9_PROMETHEUS_URL=""):
        data = monitoring.status()
    assert data["prometheus"] == {"configured": False, "reachable": False}


# ---- console API ---------------------------------------------------------------------------------


@override_settings(NUMO9_PROMETHEUS_URL="http://prometheus:9090")
def test_platform_support_sees_the_page_others_do_not() -> None:
    from tests.test_platform_lists import staff

    _post({"alerts": [_alert()]})
    with _prometheus({"availability": 0.999}):
        response = staff("platform_support").get(URL)
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["alerts"][0]["runbook"] == "RB-04"
    assert body["tiles"][0]["key"] == "availability"

    outsider = User.objects.create_user("someone@example.ca", password="x" * 12, name="Out")
    client = APIClient()
    client.force_authenticate(outsider)
    assert client.get(URL).status_code in (403, 404)
