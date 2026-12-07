"""Nightly full regeneration (O-04-T10) and its metrics.

``regenerate_all(now=None)`` — the Celery-beat job ``numo9.deadlines.regenerate_all`` (03:37
Toronto): every organisation that is not cancelled, each regenerated in its own transaction
(``engine.regenerate`` — an organisation's problem is logged and counted, the next one goes on),
so time-based statuses (due soon, overdue), horizons that moved (G-03a's 24 months, the payroll
year ahead) and anything an event missed are current every morning. The run is recorded
(``RegenerationRun``: seconds, organisations, created / updated / deleted, errors).

``render()`` — the Prometheus text served at ``GET /metrics/deadlines`` (bearer token
``NUMO9_METRICS_TOKEN``, as ``/metrics/payments``; empty token = 404):

- ``calendar_regen_seconds`` — duration of the last run (gauge) and a summary of the last 30
  runs (quantiles 0.5 / 0.95 / 1, ``_sum``, ``_count``);
- ``calendar_regen_changes`` — deadlines the last run changed, by ``kind`` (created / updated /
  deleted);
- ``calendar_regen_errors`` — organisations the last run could not regenerate;
- ``calendar_regen_last_run_timestamp_seconds`` — when the last run finished (alert when stale);
- ``calendar_deadlines`` — live deadlines by status (overdue, due soon…).

``infra/monitoring/grafana/deadlines-dashboard.json`` charts them.
"""

from __future__ import annotations

import hmac
import logging
import time
from typing import Any

from django.conf import settings
from django.db import transaction
from django.db.models import Count
from django.http import Http404, HttpRequest, HttpResponse
from django.utils import timezone
from django.views.decorators.http import require_safe

from .models import Deadline, DeadlineStatus, RegenerationRun

logger = logging.getLogger("numo9.deadlines.nightly")
JOB = "numo9.deadlines.regenerate_all"
SUMMARY_RUNS = 30
QUANTILES = (0.5, 0.95, 1.0)


def organisations() -> list[Any]:
    from numo9.tenancy.models import Organisation, OrganisationStatus

    return list(Organisation.objects.exclude(status=OrganisationStatus.CANCELLED).order_by("pk"))


def regenerate_all(now: Any = None) -> dict[str, Any]:
    """Every organisation's calendar (module docstring); returns the run's figures."""
    from .engine import regenerate

    started = time.monotonic()
    run = RegenerationRun.objects.create(started_at=now or timezone.now())
    for organisation in organisations():
        run.organisations += 1
        try:
            with transaction.atomic():
                counts = regenerate(organisation, now=now)
        except Exception:  # logged and counted: the next organisation goes on
            run.errors += 1
            logger.exception("deadline calendar of %s not regenerated", organisation.pk)
            continue
        run.created += counts["created"]
        run.updated += counts["updated"]
        run.deleted += counts["deleted"]
    run.seconds = round(time.monotonic() - started, 3)
    run.finished_at = timezone.now()
    run.save()
    return {
        "run": run.pk,
        "organisations": run.organisations,
        "created": run.created,
        "updated": run.updated,
        "deleted": run.deleted,
        "changes": run.changes,
        "errors": run.errors,
        "seconds": run.seconds,
    }


def _number(value: float) -> str:
    return f"{value:.3f}".rstrip("0").rstrip(".") or "0"


def _quantile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))]


def render() -> str:
    finished = RegenerationRun.objects.filter(finished_at__isnull=False)
    last = finished.order_by("-finished_at").first()
    recent = list(
        finished.order_by("-finished_at").values_list("seconds", flat=True)[:SUMMARY_RUNS]
    )
    lines = [
        "# HELP calendar_regen_seconds Duration of the nightly deadline calendar regeneration.",
        "# TYPE calendar_regen_seconds summary",
    ]
    for q in QUANTILES:
        lines.append(f'calendar_regen_seconds{{quantile="{q:g}"}} {_number(_quantile(recent, q))}')
    lines += [
        f"calendar_regen_seconds_sum {_number(sum(recent))}",
        f"calendar_regen_seconds_count {len(recent)}",
        "# HELP calendar_regen_last_seconds Duration of the last regeneration run.",
        "# TYPE calendar_regen_last_seconds gauge",
        f"calendar_regen_last_seconds {_number(last.seconds if last else 0)}",
        "# HELP calendar_regen_changes Deadlines changed by the last regeneration run.",
        "# TYPE calendar_regen_changes gauge",
    ]
    for kind in ("created", "updated", "deleted"):
        lines.append(f'calendar_regen_changes{{kind="{kind}"}} {getattr(last, kind, 0) or 0}')
    lines += [
        "# HELP calendar_regen_errors Organisations the last run could not regenerate.",
        "# TYPE calendar_regen_errors gauge",
        f"calendar_regen_errors {last.errors if last else 0}",
        "# HELP calendar_regen_last_run_timestamp_seconds When the last run finished.",
        "# TYPE calendar_regen_last_run_timestamp_seconds gauge",
        "calendar_regen_last_run_timestamp_seconds "
        f"{int(last.finished_at.timestamp()) if last and last.finished_at else 0}",
        "# HELP calendar_deadlines Live deadlines by status (every organisation).",
        "# TYPE calendar_deadlines gauge",
    ]
    by_status = dict(
        Deadline.objects.unscoped(reason="platform metrics: counts by status, no row data")
        .filter(deleted_at__isnull=True)
        .values_list("status")
        .annotate(n=Count("id"))
        .values_list("status", "n")
    )
    for status in DeadlineStatus.values:
        lines.append(f'calendar_deadlines{{status="{status}"}} {by_status.get(status, 0)}')
    return "\n".join(lines) + "\n"


@require_safe
def metrics_view(request: HttpRequest) -> HttpResponse:
    token = str(getattr(settings, "NUMO9_METRICS_TOKEN", "") or "")
    given = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if not token or not hmac.compare_digest(given.encode(), token.encode()):
        raise Http404
    return HttpResponse(render(), content_type="text/plain; version=0.0.4; charset=utf-8")
