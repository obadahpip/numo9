"""Prometheus metrics of online payments (P-01-T18), computed from the Connect event table.

``GET /metrics/payments`` (outside the API; bearer token ``NUMO9_METRICS_TOKEN`` — empty = the
endpoint answers 404) returns the Prometheus text format (``text/plain; version=0.0.4``):

- ``payments_webhook_lag_seconds`` — a summary of how late Connect events were over the last hour,
  by ``stage``: ``delivery`` (Stripe created → Numo9 received) and ``processing`` (received →
  processed): quantiles 0.5 / 0.95 / 0.99 / 1 (max), ``_sum`` and ``_count``;
- ``stripe_events_failed_total`` — failed processing attempts since the start (every attempt of
  an event still failing, every attempt but the last of an event that finally succeeded), by
  ``type``: a counter Grafana can ``rate()``;
- ``stripe_events_unprocessed`` — events stored and not processed yet (a backlog gauge);
- ``payments_gateways{state=…}`` — connected accounts by status card state.

Computed on scrape from local tables (no Stripe call); the S-04 Prometheus stack (Phase 5) scrapes
it, ``infra/monitoring/grafana/dashboards/payments.json`` charts it. Sentry: event processing runs
with the tags ``payments.event_type`` / ``payments.account`` (masked) / ``payments.gateway``
(``sentry_tags``), so an error is grouped by event type and account.
"""

from __future__ import annotations

import datetime as dt
import hmac
from typing import Any

from django.conf import settings
from django.db.models import Count, F, Q, Sum
from django.http import Http404, HttpRequest, HttpResponse
from django.utils import timezone
from django.views.decorators.http import require_safe

from .models import ConnectEvent, PaymentGatewayAccount

QUANTILES = (0.5, 0.95, 0.99, 1.0)
WINDOW = dt.timedelta(hours=1)


def _quantile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))
    return ordered[index]


def _number(value: float) -> str:
    return f"{value:.3f}".rstrip("0").rstrip(".") or "0"


def lags(now: dt.datetime | None = None) -> dict[str, list[float]]:
    since = (now or timezone.now()) - WINDOW
    rows = ConnectEvent.objects.filter(received_at__gte=since).values_list(
        "stripe_created", "received_at", "processed_at"
    )
    delivery, processing = [], []
    for created, received, processed in rows:
        delivery.append(max(0.0, (received - created).total_seconds()))
        if processed is not None:
            processing.append(max(0.0, (processed - received).total_seconds()))
    return {"delivery": delivery, "processing": processing}


def failed_attempts() -> dict[str, int]:
    rows = (
        ConnectEvent.objects.filter(attempts__gt=0)
        .values("type")
        .annotate(
            failing=Sum("attempts", filter=Q(processed_at__isnull=True)),
            retried=Sum(F("attempts") - 1, filter=Q(processed_at__isnull=False)),
        )
    )
    return {
        row["type"]: int(row["failing"] or 0) + int(row["retried"] or 0)
        for row in rows
        if int(row["failing"] or 0) + int(row["retried"] or 0)
    }


def render(now: dt.datetime | None = None) -> str:
    from .health import STATE_OF

    lines = [
        "# HELP payments_webhook_lag_seconds Lag of Stripe Connect webhook events over the last "
        "hour (delivery: created at Stripe to received; processing: received to processed).",
        "# TYPE payments_webhook_lag_seconds summary",
    ]
    for stage, values in lags(now).items():
        for q in QUANTILES:
            lines.append(
                f'payments_webhook_lag_seconds{{stage="{stage}",quantile="{q:g}"}} '
                f"{_number(_quantile(values, q))}"
            )
        lines.append(f'payments_webhook_lag_seconds_sum{{stage="{stage}"}} {_number(sum(values))}')
        lines.append(f'payments_webhook_lag_seconds_count{{stage="{stage}"}} {len(values)}')
    lines += [
        "# HELP stripe_events_failed_total Failed processing attempts of Stripe Connect events.",
        "# TYPE stripe_events_failed_total counter",
    ]
    failed = failed_attempts()
    if not failed:
        lines.append('stripe_events_failed_total{type="all"} 0')
    for event_type, count in sorted(failed.items()):
        lines.append(f'stripe_events_failed_total{{type="{event_type}"}} {count}')
    backlog = ConnectEvent.objects.filter(processed_at__isnull=True).count()
    lines += [
        "# HELP stripe_events_unprocessed Stripe Connect events stored and not processed yet.",
        "# TYPE stripe_events_unprocessed gauge",
        f"stripe_events_unprocessed {backlog}",
        "# HELP payments_gateways Connected Stripe accounts by state.",
        "# TYPE payments_gateways gauge",
    ]
    states: dict[str, int] = {}
    for row in (
        PaymentGatewayAccount.objects.filter(disconnected_at__isnull=True)
        .values("status", "unreachable_since")
        .annotate(n=Count("id"))
    ):
        state = (
            "unreachable"
            if row["unreachable_since"] is not None
            else STATE_OF.get(row["status"], "onboarding")
        )
        states[state] = states.get(state, 0) + int(row["n"])
    for state in ("onboarding", "active", "restricted", "unreachable"):
        lines.append(f'payments_gateways{{state="{state}"}} {states.get(state, 0)}')
    return "\n".join(lines) + "\n"


@require_safe
def metrics_view(request: HttpRequest) -> HttpResponse:
    token = str(getattr(settings, "NUMO9_METRICS_TOKEN", "") or "")
    given = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if not token or not hmac.compare_digest(given.encode(), token.encode()):
        raise Http404
    return HttpResponse(render(), content_type="text/plain; version=0.0.4; charset=utf-8")


def sentry_tags(event: Any) -> dict[str, str]:
    """Tag what Sentry captures while an event is processed — on the isolation scope (one per
    Celery task / request), so an error raised by a handler and reported by the task carries them:
    the event type, the account (masked) and the gateway. Returns the tags."""
    account = str(getattr(event, "account", "") or "")
    tags = {
        "payments.event_type": str(getattr(event, "type", "")),
        "payments.account": f"acct_…{account[-4:]}" if account else "-",
        "payments.gateway": str(getattr(event, "gateway_id", None) or "-"),
    }
    import sentry_sdk

    scope = sentry_sdk.get_isolation_scope()
    for key, value in tags.items():
        scope.set_tag(key, value)
    return tags
