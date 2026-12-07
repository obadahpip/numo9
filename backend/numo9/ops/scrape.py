"""Prometheus scrape endpoints of the Django process (S-04-T04).

``GET /metrics/django`` — django-prometheus request / response / latency / exception metrics
(``django_http_*``) of every gunicorn worker. Gunicorn runs several worker processes, so
``prometheus_client`` runs in **multiprocess mode** when ``PROMETHEUS_MULTIPROC_DIR`` is set (the
image sets it; ``gunicorn.conf.py`` empties it at start and marks dead workers): the endpoint
aggregates every worker's samples. Without the variable (dev, tests) it serves the process'
own registry.

Every ``/metrics/*`` endpoint answers only with ``Authorization: Bearer <NUMO9_METRICS_TOKEN>``
and is a **404** otherwise (an empty token turns the endpoints off) — the same rule as
``/metrics/payments`` (P-01-T18). They hold platform-wide counters, never tenant data.
"""

from __future__ import annotations

import hmac
import os

from django.conf import settings
from django.http import Http404, HttpRequest, HttpResponse
from django.views.decorators.http import require_safe

CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"


def check_token(request: HttpRequest) -> None:
    """404 unless the request carries the scrape token (constant-time comparison)."""
    token = str(getattr(settings, "NUMO9_METRICS_TOKEN", "") or "")
    given = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if not token or not hmac.compare_digest(given.encode(), token.encode()):
        raise Http404


def django_metrics() -> bytes:
    from prometheus_client import REGISTRY, CollectorRegistry, generate_latest, multiprocess

    if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)  # type: ignore[no-untyped-call]
        return generate_latest(registry)
    return generate_latest(REGISTRY)


@require_safe
def django_metrics_view(request: HttpRequest) -> HttpResponse:
    check_token(request)
    return HttpResponse(django_metrics(), content_type=CONTENT_TYPE)
