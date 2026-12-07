"""Production monitoring for the console's "Operations › Monitoring" page (S-04-T12).

Two sources, both internal:

- **Incidents** — Alertmanager posts every notification to ``POST /webhooks/alertmanager``
  (bearer ``NUMO9_ALERT_WEBHOOK_TOKEN``; route ``numo9-console`` with ``continue: true`` in
  infra/monitoring/alertmanager): ``record_notification`` upserts one ``Incident`` per alert
  fingerprint (firing → resolved). The watchdog heartbeat is never recorded.
- **Status** — ``status()`` asks Prometheus' HTTP API (``NUMO9_PROMETHEUS_URL``, the monitoring
  network address, never public) for the SLO indicators of docs/operations/slo.md, the views
  returning the most 5xx in the last hour and the API p95 over the last 24 hours. Prometheus
  unreachable or not configured → every tile is ``unknown`` and the page says so; nothing fails.
"""

from __future__ import annotations

import datetime as dt
import hmac
import json
import logging
from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.db import transaction
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .models import Incident, IncidentStatus

logger = logging.getLogger("numo9.ops")

WATCHDOG = "NUMO9Watchdog"
TIMEOUT = 3.0
RESP = "django_http_responses_total_by_status_view_method_total"
LATENCY = "django_http_requests_latency_seconds_by_view_method_bucket"


def _p95(selector: str = "", window: str = "5m") -> str:
    inner = f"{LATENCY}{{{selector}}}" if selector else LATENCY
    return f"histogram_quantile(0.95, sum by (le) (rate({inner}[{window}])))"


@dataclass(frozen=True)
class Tile:
    key: str
    query: str
    target: float
    unit: str  # "ratio" | "seconds"
    better: str  # "higher" | "lower"


#: The SLO tiles (docs/operations/slo.md §1), in display order.
TILES: tuple[Tile, ...] = (
    Tile(
        "availability",
        'avg_over_time(probe_success{job="blackbox-http"}[30d])',
        0.995,
        "ratio",
        "higher",
    ),
    Tile(
        "error_rate",
        f'sum(rate({RESP}{{status=~"5.."}}[5m])) / clamp_min(sum(rate({RESP}[5m])), 1e-9)',
        0.01,
        "ratio",
        "lower",
    ),
    Tile("api_p95", _p95(), 0.8, "seconds", "lower"),
    Tile("report_p95", _p95('view="report-run"'), 3.0, "seconds", "lower"),
    Tile(
        "dashboard_p95", _p95('view=~"org-dashboard|practice-dashboard"'), 1.5, "seconds", "lower"
    ),
    Tile("queue_lag", "max(numo9_job_queue_lag_seconds)", 60.0, "seconds", "lower"),
)
TOP_ERRORS = f'topk(5, sum by (view) (increase({RESP}{{status=~"5.."}}[1h])) > 0)'
LATENCY_SERIES = _p95(window="15m")


# ---- incidents (Alertmanager webhook) ------------------------------------------------------


def _when(value: Any) -> dt.datetime | None:
    if not value or str(value).startswith("0001-01-01"):
        return None  # Alertmanager's zero time = no end yet
    parsed = parse_datetime(str(value))
    return parsed if parsed is None or parsed.tzinfo else timezone.make_aware(parsed, dt.UTC)


def _text(value: Any, limit: int) -> str:
    return str(value or "")[:limit]


def record_notification(payload: dict[str, Any], now: dt.datetime | None = None) -> int:
    """Upsert one incident per alert of an Alertmanager webhook payload (version 4)."""
    now = now or timezone.now()
    recorded = 0
    for alert in payload.get("alerts") or []:
        labels = {str(k): str(v) for k, v in (alert.get("labels") or {}).items()}
        name = labels.get("alertname", "")
        fingerprint = _text(alert.get("fingerprint"), 64)
        if not name or not fingerprint or name == WATCHDOG:
            continue
        notes = alert.get("annotations") or {}
        status = (
            IncidentStatus.RESOLVED if alert.get("status") == "resolved" else IncidentStatus.FIRING
        )
        started = _when(alert.get("startsAt")) or now
        fields = {
            "alertname": _text(name, 200),
            "severity": _text(labels.get("severity"), 20),
            "service": _text(labels.get("service"), 50),
            "status": status,
            "summary": _text(notes.get("summary"), 500),
            "metric": _text(notes.get("metric"), 300),
            "threshold": _text(notes.get("threshold"), 200),
            "duration": _text(notes.get("duration"), 20),
            "runbook": _text(labels.get("runbook"), 10),
            "runbook_url": _text(labels.get("runbook_url") or notes.get("runbook_url"), 300),
            "labels": labels,
            "ended_at": _when(alert.get("endsAt")) if status == IncidentStatus.RESOLVED else None,
            "last_notified_at": now,
        }
        with transaction.atomic():
            incident = Incident.objects.select_for_update().filter(fingerprint=fingerprint).first()
            if incident is None:
                Incident.objects.create(fingerprint=fingerprint, started_at=started, **fields)
            else:
                if incident.status == IncidentStatus.RESOLVED and status == IncidentStatus.FIRING:
                    fields["started_at"] = started  # fired again: a new episode
                for key, value in fields.items():
                    setattr(incident, key, value)
                incident.notifications += 1
                incident.save()
        recorded += 1
    return recorded


@csrf_exempt
@require_POST
def alertmanager_webhook(request: HttpRequest) -> HttpResponse:
    token = str(getattr(settings, "NUMO9_ALERT_WEBHOOK_TOKEN", "") or "")
    given = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if not token or not hmac.compare_digest(given.encode(), token.encode()):
        raise Http404
    try:
        payload = json.loads(request.body or b"{}")
    except ValueError:
        return JsonResponse({"detail": "invalid JSON"}, status=400)
    if not isinstance(payload, dict):
        return JsonResponse({"detail": "invalid payload"}, status=400)
    recorded = record_notification(payload)
    logger.info("ops.alertmanager.notification", extra={"recorded": recorded})
    return JsonResponse({"recorded": recorded})


def incident_dict(incident: Incident) -> dict[str, Any]:
    return {
        "id": incident.fingerprint,
        "alertname": incident.alertname,
        "severity": incident.severity,
        "service": incident.service,
        "status": incident.status,
        "summary": incident.summary,
        "metric": incident.metric,
        "threshold": incident.threshold,
        "duration": incident.duration,
        "runbook": incident.runbook,
        "runbook_url": incident.runbook_url,
        "started_at": incident.started_at,
        "ended_at": incident.ended_at,
        "notifications": incident.notifications,
    }


# ---- status (Prometheus HTTP API) -----------------------------------------------------------


class PrometheusUnavailable(Exception):
    pass


def _prometheus(path: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    import httpx

    base = str(getattr(settings, "NUMO9_PROMETHEUS_URL", "") or "").rstrip("/")
    if not base:
        raise PrometheusUnavailable("NUMO9_PROMETHEUS_URL is not set")
    try:
        response = httpx.get(f"{base}{path}", params=params, timeout=TIMEOUT)
        response.raise_for_status()
        body = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise PrometheusUnavailable(type(exc).__name__) from exc
    if body.get("status") != "success":
        raise PrometheusUnavailable(str(body.get("error", "query failed"))[:200])
    return list(body.get("data", {}).get("result") or [])


def _number(raw: Any) -> float | None:
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return None if value != value or value in (float("inf"), float("-inf")) else value  # NaN/inf


def _state(tile: Tile, value: float | None) -> str:
    if value is None:
        return "unknown"
    ok = value >= tile.target if tile.better == "higher" else value <= tile.target
    return "ok" if ok else "breach"


def status(now: dt.datetime | None = None) -> dict[str, Any]:
    now = now or timezone.now()
    reachable = True
    tiles: list[dict[str, Any]] = []
    for tile in TILES:
        value: float | None = None
        if reachable:
            try:
                result = _prometheus("/api/v1/query", {"query": tile.query})
                value = _number(result[0]["value"][1]) if result else None
            except PrometheusUnavailable as exc:
                logger.warning("ops.prometheus.unavailable %s", exc)
                reachable = False
        tiles.append(
            {
                "key": tile.key,
                "value": value,
                "target": tile.target,
                "unit": tile.unit,
                "better": tile.better,
                "state": _state(tile, value),
            }
        )
    top_errors: list[dict[str, Any]] = []
    latency: list[dict[str, Any]] = []
    if reachable:
        try:
            for row in _prometheus("/api/v1/query", {"query": TOP_ERRORS}):
                count = _number(row["value"][1])
                if count is not None:
                    top_errors.append({"view": row["metric"].get("view", ""), "count": count})
            start = now - dt.timedelta(hours=24)
            series = _prometheus(
                "/api/v1/query_range",
                {
                    "query": LATENCY_SERIES,
                    "start": start.timestamp(),
                    "end": now.timestamp(),
                    "step": 900,
                },
            )
            for stamp, raw in series[0]["values"] if series else []:
                latency.append(
                    {"t": dt.datetime.fromtimestamp(float(stamp), dt.UTC), "value": _number(raw)}
                )
        except PrometheusUnavailable as exc:
            logger.warning("ops.prometheus.unavailable %s", exc)
            reachable = False
    open_incidents = Incident.objects.filter(status=IncidentStatus.FIRING).order_by("-started_at")
    recent = Incident.objects.order_by("-started_at")[:50]
    return {
        "generated_at": now,
        "prometheus": {
            "configured": bool(getattr(settings, "NUMO9_PROMETHEUS_URL", "")),
            "reachable": reachable,
        },
        "tiles": tiles,
        "alerts": [incident_dict(i) for i in open_incidents],
        "incidents": [incident_dict(i) for i in recent],
        "top_errors": top_errors,
        "latency": latency,
    }
