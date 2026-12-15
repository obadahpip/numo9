"""Installation activity (W-02-T16; health in T22): what an installation did, for its
organisation and accountant — the W-01 request log of its OAuth client (method, path, status,
latency — never a body) and the webhook deliveries of its endpoints, newest first."""

from __future__ import annotations

from typing import Any

from numo9.public_api.models import ApiRequestLog, WebhookDelivery

from .models import AppInstallation
from .presenter import installation_body

LIMIT = 50


def calls(row: AppInstallation, limit: int = LIMIT) -> list[dict[str, Any]]:
    if row.oauth_client is None:
        return []
    found = ApiRequestLog.objects.filter(credential_id=str(row.oauth_client.public_id)).order_by(
        "-created_at", "-pk"
    )[:limit]
    return [
        {
            "at": log.created_at,
            "method": log.method,
            "path": log.path,
            "status_code": log.status_code,
            "latency_ms": log.latency_ms,
        }
        for log in found
    ]


def deliveries(row: AppInstallation, limit: int = LIMIT) -> list[dict[str, Any]]:
    endpoints = list(row.webhooks.values_list("endpoint_id", flat=True))
    found = WebhookDelivery.objects.filter(endpoint_id__in=endpoints).order_by(
        "-scheduled_at", "-pk"
    )[:limit]
    return [
        {
            "at": d.attempted_at or d.scheduled_at,
            "event_type": d.event_type,
            "attempt": d.attempt,
            "status": d.status,
            "status_code": d.status_code,
            "error": d.error,
        }
        for d in found
    ]


def health(row: AppInstallation) -> dict[str, Any]:
    from .health import health_of

    return health_of(row)


def activity(row: AppInstallation) -> dict[str, Any]:
    return {
        "installation": installation_body(row),
        "health": health(row),
        "calls": calls(row),
        "deliveries": deliveries(row),
    }
