"""Business metrics for Prometheus (S-04-T05): ``GET /metrics/business``.

Computed on scrape from the database (platform-wide, no tenant data, no names) — cheap indexed
aggregates, scraped once a minute:

- ``numo9_journal_entries_posted_total`` — journal entries posted since the start (the sum of every
  organisation's gap-free journal numbering, ``JournalSequence.next_number - 1``): a counter, so
  ``rate()`` is the **posting rate**;
- ``numo9_import_jobs_total{task, outcome}`` — finished import jobs (spreadsheet imports, bank
  statement imports, Xero migration) by outcome ``succeeded`` / ``failed`` / ``dead``: a counter
  while job runs are kept (A-08 retention 30 days — use ``increase()`` over hours, not months);
- ``numo9_import_job_duration_seconds{task}`` — a summary (``_sum``, ``_count``) and
  ``numo9_import_job_duration_quantile_seconds{task, quantile}`` (0.5 / 0.95 / 1 = max) of import
  jobs finished in the last 24 hours;
- ``numo9_import_runs{status}`` — spreadsheet import runs by status (B-03);
- ``numo9_webhook_processing_lag_seconds{source}`` — age of the oldest webhook work waiting:
  ``billing`` (Stripe subscription events not processed), ``connect`` (Stripe Connect events
  not processed), ``public_api`` (outgoing deliveries overdue); 0 when nothing waits;
- ``numo9_tax_payments{route, status}`` — tax payments (G-09 / P-06) by route and status;
- ``numo9_dunning_queue`` — subscriptions past due (in dunning, non-demo);
  ``numo9_dunning_reminders_sent_total`` — dunning steps taken (U-04-T09);
- ``numo9_jobs{status}`` — job runs still going (queued / running / retrying);
  ``numo9_job_queue_lag_seconds{queue}`` — age of the oldest job waiting to start in each queue
  (SLO-5: < 60 s);
- ``numo9_test_alert_active{raised_by}`` — 1 while an alert drill's test alert is raised
  (S-04-T13, ``numo9.ops.drill``);
- ``numo9_integrity_failures{check}`` — organisations failing each check of the latest nightly
  integrity run (T-05H-T13, ``numo9.support.integrity``), 0 when all pass.

Bearer token as every ``/metrics/*`` endpoint (``numo9.ops.scrape.check_token``).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Iterator

from django.db.models import Count, F, Min, Q, Sum
from django.http import HttpRequest, HttpResponse
from django.utils import timezone
from django.views.decorators.http import require_safe
from prometheus_client import CollectorRegistry, generate_latest
from prometheus_client.core import (
    CounterMetricFamily,
    GaugeMetricFamily,
    Metric,
    SummaryMetricFamily,
)
from prometheus_client.registry import Collector

from .scrape import CONTENT_TYPE, check_token

#: Job types counted as imports (task name prefixes).
IMPORT_TASKS: tuple[str, ...] = (
    "numo9.imports.",
    "numo9.banking.commit_statement_import",
    "numo9.xero_import.",
)
OUTCOMES: tuple[str, ...] = ("succeeded", "failed", "dead")
DURATION_WINDOW = dt.timedelta(hours=24)
QUANTILES: tuple[float, ...] = (0.5, 0.95, 1.0)


def _import_filter() -> Q:
    query = Q()
    for prefix in IMPORT_TASKS:
        query |= Q(task_name__startswith=prefix)
    return query


def _age(now: dt.datetime, since: dt.datetime | None) -> float:
    return max(0.0, (now - since).total_seconds()) if since else 0.0


def _quantile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))]


def posted_entries() -> int:
    from numo9.ledger.models import JournalSequence

    total = JournalSequence._base_manager.aggregate(n=Sum(F("next_number") - 1))["n"]
    return int(total or 0)


def import_jobs() -> dict[tuple[str, str], int]:
    from numo9.jobs.models import JobRun

    rows = (
        JobRun.platform_runs.filter(_import_filter(), status__in=OUTCOMES)
        .values("task_name", "status")
        .annotate(n=Count("id"))
    )
    return {(row["task_name"], row["status"]): int(row["n"]) for row in rows}


def import_durations(now: dt.datetime) -> dict[str, list[float]]:
    from numo9.jobs.models import JobRun

    rows = JobRun.platform_runs.filter(
        _import_filter(),
        finished_at__gte=now - DURATION_WINDOW,
        started_at__isnull=False,
    ).values_list("task_name", "started_at", "finished_at")
    durations: dict[str, list[float]] = {}
    for task, started, finished in rows:
        if started is None or finished is None:
            continue
        durations.setdefault(task, []).append(max(0.0, (finished - started).total_seconds()))
    return durations


def import_runs() -> dict[str, int]:
    from numo9.imports.models import ImportRun, ImportRunStatus

    counts = dict.fromkeys(ImportRunStatus.values, 0)
    for row in ImportRun._base_manager.values("status").annotate(n=Count("id")):
        counts[row["status"]] = int(row["n"])
    return counts


def webhook_lag(now: dt.datetime) -> dict[str, float]:
    from numo9.billing.models import StripeEvent
    from numo9.payments.models import ConnectEvent
    from numo9.public_api.models import DeliveryStatus, WebhookDelivery

    billing = StripeEvent.objects.filter(processed_at__isnull=True).aggregate(t=Min("received_at"))
    connect = ConnectEvent.objects.filter(processed_at__isnull=True).aggregate(t=Min("received_at"))
    public = WebhookDelivery._base_manager.filter(
        status=DeliveryStatus.PENDING, scheduled_at__lte=now
    ).aggregate(t=Min("scheduled_at"))
    return {
        "billing": _age(now, billing["t"]),
        "connect": _age(now, connect["t"]),
        "public_api": _age(now, public["t"]),
    }


def tax_payments() -> dict[tuple[str, str], int]:
    from numo9.taxpayments.models import TaxPayment

    rows = (
        TaxPayment._base_manager.filter(deleted_at__isnull=True)
        .values("route", "status")
        .annotate(n=Count("id"))
    )
    return {(row["route"], row["status"]): int(row["n"]) for row in rows}


def dunning() -> tuple[int, int]:
    from numo9.billing.models import DunningReminder
    from numo9.entitlements.models import SubscriptionStatus
    from numo9.platform.metrics import _live

    queue = _live().filter(status=SubscriptionStatus.PAST_DUE).count()
    return queue, DunningReminder._base_manager.count()


def jobs(now: dt.datetime) -> tuple[dict[str, int], dict[str, float]]:
    from numo9.jobs.models import ACTIVE, JobRun, JobStatus
    from numo9.jobs.queues import QUEUE_NAMES

    counts = dict.fromkeys(sorted(ACTIVE), 0)
    for row in (
        JobRun.platform_runs.filter(status__in=ACTIVE).values("status").annotate(n=Count("id"))
    ):
        counts[row["status"]] = int(row["n"])
    lag = dict.fromkeys(QUEUE_NAMES, 0.0)
    for queue_row in (
        JobRun.platform_runs.filter(status=JobStatus.QUEUED)
        .values("queue")
        .annotate(oldest=Min("created_at"))
    ):
        lag[queue_row["queue"]] = _age(now, queue_row["oldest"])
    return counts, lag


class BusinessCollector(Collector):
    """Collects every business metric at scrape time (module docstring)."""

    def __init__(self, now: dt.datetime | None = None) -> None:
        self.now = now

    def collect(self) -> Iterable[Metric]:
        return list(self._collect(self.now or timezone.now()))

    def _collect(self, now: dt.datetime) -> Iterator[Metric]:
        posted = CounterMetricFamily(
            "numo9_journal_entries_posted",
            "Journal entries posted since the start (rate() = posting rate).",
        )
        posted.add_metric([], posted_entries())
        yield posted

        imports = CounterMetricFamily(
            "numo9_import_jobs", "Finished import jobs by outcome.", labels=["task", "outcome"]
        )
        counted = import_jobs()
        tasks = sorted({task for task, _ in counted} | {"numo9.imports.apply"})
        for task in tasks:
            for outcome in OUTCOMES:
                imports.add_metric([task, outcome], counted.get((task, outcome), 0))
        yield imports

        duration = SummaryMetricFamily(
            "numo9_import_job_duration_seconds",
            "Duration of import jobs finished in the last 24 hours.",
            labels=["task"],
        )
        quantiles = GaugeMetricFamily(
            "numo9_import_job_duration_quantile_seconds",
            "Quantiles (0.5, 0.95, 1 = max) of import job duration over the last 24 hours.",
            labels=["task", "quantile"],
        )
        for task, values in sorted(import_durations(now).items()):
            duration.add_metric([task], count_value=len(values), sum_value=sum(values))
            for q in QUANTILES:
                quantiles.add_metric([task, f"{q:g}"], _quantile(values, q))
        yield duration
        yield quantiles

        runs = GaugeMetricFamily(
            "numo9_import_runs", "Spreadsheet import runs by status.", labels=["status"]
        )
        for status, n in sorted(import_runs().items()):
            runs.add_metric([status], n)
        yield runs

        lag = GaugeMetricFamily(
            "numo9_webhook_processing_lag_seconds",
            "Age of the oldest webhook work waiting (0 = none), by source.",
            labels=["source"],
        )
        for source, seconds in webhook_lag(now).items():
            lag.add_metric([source], round(seconds, 3))
        yield lag

        payments = GaugeMetricFamily(
            "numo9_tax_payments", "Tax payments by route and status.", labels=["route", "status"]
        )
        for (route, status), n in sorted(tax_payments().items()):
            payments.add_metric([route, status], n)
        yield payments

        queue, reminders = dunning()
        dunning_queue = GaugeMetricFamily(
            "numo9_dunning_queue", "Subscriptions past due (in dunning), demo excluded."
        )
        dunning_queue.add_metric([], queue)
        yield dunning_queue
        sent = CounterMetricFamily(
            "numo9_dunning_reminders_sent", "Dunning steps taken (reminders and read-only)."
        )
        sent.add_metric([], reminders)
        yield sent

        from .drill import current as drill_state

        drill = drill_state()
        test_alert = GaugeMetricFamily(
            "numo9_test_alert_active",
            "1 while an alert drill's test alert is raised (S-04-T13, /ops/test-alert).",
            labels=["raised_by"],
        )
        test_alert.add_metric([drill["raised_by"] if drill else ""], 1 if drill else 0)
        yield test_alert

        from numo9.support.integrity import failures_by_check

        integrity = GaugeMetricFamily(
            "numo9_integrity_failures",
            "Organisations failing each check of the latest nightly integrity run (T-05H-T13).",
            labels=["check"],
        )
        for check, n in sorted(failures_by_check().items()):
            integrity.add_metric([check], n)
        yield integrity

        counts, queue_lag = jobs(now)
        active = GaugeMetricFamily("numo9_jobs", "Job runs still going.", labels=["status"])
        for status, n in counts.items():
            active.add_metric([status], n)
        yield active
        oldest = GaugeMetricFamily(
            "numo9_job_queue_lag_seconds",
            "Age of the oldest job waiting to start, per queue (SLO-5: < 60 s).",
            labels=["queue"],
        )
        for name, seconds in sorted(queue_lag.items()):
            oldest.add_metric([name], round(seconds, 3))
        yield oldest


def render(now: dt.datetime | None = None) -> bytes:
    registry = CollectorRegistry(auto_describe=False)
    registry.register(BusinessCollector(now))
    return generate_latest(registry)


@require_safe
def business_metrics_view(request: HttpRequest) -> HttpResponse:
    check_token(request)
    return HttpResponse(render(), content_type=CONTENT_TYPE)
