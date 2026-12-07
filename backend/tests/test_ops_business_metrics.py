"""S-04-T05 — business metrics at /metrics/business: posting rate, import job duration and
failures, webhook processing lag, tax-payment status counts, dunning queue, job queue lag.
Acceptance "metrics exposed and scraped": the endpoint is scraped with the test client (bearer
token) and parsed with Prometheus' own text-format parser, as the S-04-T04 scrape job does."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client, override_settings
from django.utils import timezone
from prometheus_client.parser import text_string_to_metric_families

from numo9.billing.models import StripeEvent
from numo9.jobs.models import JobRun
from numo9.ledger.models import JournalSequence
from numo9.ops import business
from numo9.tenancy.models import Organisation
from tests.entitlement_helpers import package, subscribe

pytestmark = pytest.mark.django_db
TOKEN = "scrape-" + "b" * 20  # a test placeholder


def _scrape() -> dict[str, Any]:
    with override_settings(NUMO9_METRICS_TOKEN=TOKEN):
        response = Client().get("/metrics/business", HTTP_AUTHORIZATION=f"Bearer {TOKEN}")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/plain; version=0.0.4")
    return {f.name: f for f in text_string_to_metric_families(response.content.decode())}


def _value(families: dict[str, Any], name: str, sample: str, **labels: str) -> float:
    for s in families[name].samples:
        if s.name == sample and all(s.labels.get(k) == v for k, v in labels.items()):
            return float(s.value)
    raise AssertionError(f"{sample} {labels} not exposed")


def _job(org: Organisation, task: str, status: str, **fields: Any) -> JobRun:
    run = JobRun.platform_runs.create(
        organisation=org,
        task_name=task,
        status=status,
        queue=fields.pop("queue", "reports"),
        idempotency_key=f"{task}:{status}:{JobRun.platform_runs.count()}",
        **fields,
    )
    return run


def test_the_endpoint_needs_the_token() -> None:
    with override_settings(NUMO9_METRICS_TOKEN=TOKEN):
        assert Client().get("/metrics/business").status_code == 404
    with override_settings(NUMO9_METRICS_TOKEN=""):
        assert Client().get("/metrics/business").status_code == 404


def test_every_family_is_exposed_on_an_empty_platform() -> None:
    families = _scrape()
    assert {
        "numo9_journal_entries_posted",
        "numo9_import_jobs",
        "numo9_import_job_duration_seconds",
        "numo9_import_job_duration_quantile_seconds",
        "numo9_import_runs",
        "numo9_webhook_processing_lag_seconds",
        "numo9_tax_payments",
        "numo9_dunning_queue",
        "numo9_dunning_reminders_sent",
        "numo9_jobs",
        "numo9_job_queue_lag_seconds",
    } <= families.keys()
    assert families["numo9_journal_entries_posted"].type == "counter"
    assert families["numo9_import_jobs"].type == "counter"
    for source in ("billing", "connect", "public_api"):
        lag = _value(
            families,
            "numo9_webhook_processing_lag_seconds",
            "numo9_webhook_processing_lag_seconds",
            source=source,
        )
        assert lag == 0.0  # nothing waits
    for queue in ("high", "default", "io", "reports"):
        assert (
            _value(
                families, "numo9_job_queue_lag_seconds", "numo9_job_queue_lag_seconds", queue=queue
            )
            == 0.0
        )


def test_figures_match_the_fixture() -> None:
    now = timezone.now()
    a = Organisation.objects.create(name="Metrics A Inc.")
    b = Organisation.objects.create(name="Metrics B Inc.")
    # Posting: A has posted 10 entries, B 5 → 15.
    for org, next_number in ((a, 11), (b, 6)):
        JournalSequence._base_manager.update_or_create(
            organisation=org, defaults={"next_number": next_number}
        )
    # Imports: two succeeded (60 s and 120 s, finished in the last 24 h), one failed, one dead;
    # a succeeded job finished 2 days ago counts in the total but not in the 24 h durations.
    for started_ago, took in ((600, 60), (900, 120)):
        _job(
            a,
            "numo9.imports.apply",
            "succeeded",
            started_at=now - dt.timedelta(seconds=started_ago),
            finished_at=now - dt.timedelta(seconds=started_ago - took),
        )
    _job(
        a,
        "numo9.imports.apply",
        "succeeded",
        started_at=now - dt.timedelta(days=2, seconds=30),
        finished_at=now - dt.timedelta(days=2),
    )
    _job(a, "numo9.imports.apply", "failed")
    _job(b, "numo9.banking.commit_statement_import", "dead")
    _job(b, "numo9.reports.export", "failed")  # not an import
    # Queue lag: a job waiting 90 s in "reports", one in "default" waiting 10 s.
    waiting = _job(a, "numo9.reports.export", "queued", queue="reports")
    JobRun.platform_runs.filter(pk=waiting.pk).update(created_at=now - dt.timedelta(seconds=90))
    recent = _job(a, "numo9.reports.export", "queued", queue="default")
    JobRun.platform_runs.filter(pk=recent.pk).update(created_at=now - dt.timedelta(seconds=10))
    # Billing webhook: an event not processed, received 120 s ago.
    StripeEvent.objects.create(
        event_id="evt_ops_metric_1",
        type="invoice.paid",
        payload={},
        stripe_created=now - dt.timedelta(seconds=125),
        received_at=now - dt.timedelta(seconds=120),
    )
    # Dunning: one past-due subscription.
    subscribe(b, package("basic", ["accounting"]), "past_due")

    families = _scrape()

    assert (
        _value(families, "numo9_journal_entries_posted", "numo9_journal_entries_posted_total") >= 15
    )
    imports = "numo9_import_jobs"
    total = "numo9_import_jobs_total"
    assert _value(families, imports, total, task="numo9.imports.apply", outcome="succeeded") == 3
    assert _value(families, imports, total, task="numo9.imports.apply", outcome="failed") == 1
    assert (
        _value(
            families, imports, total, task="numo9.banking.commit_statement_import", outcome="dead"
        )
        == 1
    )
    assert not any(
        s.labels.get("task") == "numo9.reports.export" for s in families[imports].samples
    )
    duration = "numo9_import_job_duration_seconds"
    assert _value(families, duration, f"{duration}_count", task="numo9.imports.apply") == 2
    assert _value(families, duration, f"{duration}_sum", task="numo9.imports.apply") == 180
    quantile = "numo9_import_job_duration_quantile_seconds"
    assert _value(families, quantile, quantile, task="numo9.imports.apply", quantile="1") == 120
    lag = "numo9_webhook_processing_lag_seconds"
    assert 119 <= _value(families, lag, lag, source="billing") < 180
    queue = "numo9_job_queue_lag_seconds"
    assert 89 <= _value(families, queue, queue, queue="reports") < 150
    assert 9 <= _value(families, queue, queue, queue="default") < 60
    assert _value(families, "numo9_jobs", "numo9_jobs", status="queued") == 2
    assert _value(families, "numo9_dunning_queue", "numo9_dunning_queue") == 1


def test_tax_payment_counts_by_route_and_status(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        business,
        "tax_payments",
        lambda: {("provider", "failed"): 2, ("assisted", "confirmed"): 5},
    )
    families = _scrape()
    name = "numo9_tax_payments"
    assert _value(families, name, name, route="provider", status="failed") == 2
    assert _value(families, name, name, route="assisted", status="confirmed") == 5


def test_tax_payment_query_runs_on_the_real_table() -> None:
    assert business.tax_payments() == {}
