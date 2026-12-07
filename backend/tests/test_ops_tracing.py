"""S-04-T07 — OpenTelemetry traces for report runs and import jobs.

Acceptance "trace of a 12-month report visible" needs Tempo/Grafana on the production server;
here the spans go to an in-memory exporter, which shows exactly what Tempo would receive: a
``report.run`` span for a 12-month P&L with its ``report.compute`` child, and a ``job …`` span
for an import job (with the error recorded when it fails)."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from typing import Any
from unittest import mock

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from numo9.jobs.runtime import JobError, org_job, start_job
from numo9.ledger import year_end_fixture
from numo9.ops import tracing
from numo9.reports.engine import registry
from numo9.reports.runner import report_body
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.job_helpers import deliver

TODAY = dt.date(2026, 12, 31)
YEAR = {"date_from": "2026-01-01", "date_to": "2026-12-31"}


@pytest.fixture
def spans() -> Iterator[InMemorySpanExporter]:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracing.configure(provider)
    yield exporter
    tracing.configure(None)


@org_job(name="numo9.imports.tests_trace_apply", max_retries=0)
def traced_import(*, org_id: str, fail: bool = False) -> dict[str, int]:
    with tracing.span("import.rows", rows=3):
        if fail:
            raise JobError(_error())
    return {"rows": 3}


def _error() -> Any:
    from numo9.i18n import errors

    return errors.JOB_NOT_QUEUED


def test_without_a_collector_spans_are_no_ops() -> None:
    with tracing.span("report.run", **{"numo9.report": "x"}) as current:
        assert not current.is_recording()
    assert tracing.init_tracing("", service="backend", environment="test") is False


@pytest.mark.django_db
def test_a_12_month_report_run_is_one_trace(spans: InMemorySpanExporter) -> None:
    from django.core.cache import cache

    from numo9.orgsettings.service import get_settings

    cache.clear()
    org = year_end_fixture.load()
    with org_context(org):
        get_settings(org)
    report = registry.get("profit_and_loss")

    report_body(org, report, {**YEAR, "book": "accounting"}, today=TODAY)
    report_body(org, report, {**YEAR, "book": "accounting"}, today=TODAY)  # cached

    finished = spans.get_finished_spans()
    runs = [s for s in finished if s.name == "report.run"]
    computes = [s for s in finished if s.name == "report.compute"]
    assert len(runs) == 2 and len(computes) == 1
    first, second = runs
    assert first.attributes["numo9.report"] == "profit_and_loss"
    assert first.attributes["numo9.org_id"] == str(org.public_id)
    assert first.attributes["numo9.report.date_from"] == "2026-01-01"
    assert first.attributes["numo9.report.date_to"] == "2026-12-31"  # 12 months
    assert first.attributes["numo9.report.cache_hit"] is False
    assert second.attributes["numo9.report.cache_hit"] is True
    assert computes[0].parent is not None
    assert computes[0].parent.span_id == first.context.span_id
    assert computes[0].context.trace_id == first.context.trace_id


@pytest.mark.django_db
def test_an_import_job_is_traced_with_its_ids(
    spans: InMemorySpanExporter, sent: list[dict[str, Any]]
) -> None:
    org = Organisation.objects.create(name="Trace Imports Inc.")
    run = start_job(traced_import, organisation=org, key="trace-ok")

    deliver(traced_import, sent[0])

    finished = {s.name: s for s in spans.get_finished_spans()}
    job = finished["job numo9.imports.tests_trace_apply"]
    assert job.attributes["numo9.job_id"] == str(run.public_id)
    assert job.attributes["numo9.org_id"] == str(org.public_id)
    assert job.attributes["numo9.job_queue"] == run.queue
    parent = finished["import.rows"].parent
    assert parent is not None and parent.span_id == job.context.span_id
    assert job.status.status_code != StatusCode.ERROR


@pytest.mark.django_db
def test_a_failing_import_job_records_the_error(
    spans: InMemorySpanExporter, sent: list[dict[str, Any]]
) -> None:
    org = Organisation.objects.create(name="Trace Failures Inc.")
    start_job(traced_import, organisation=org, key="trace-fail", fail=True)

    with pytest.raises(Exception):  # noqa: B017 - the job's own error, re-raised by apply()
        deliver(traced_import, sent[0])

    job = next(s for s in spans.get_finished_spans() if s.name.startswith("job "))
    assert job.status.status_code == StatusCode.ERROR
    assert any(event.name == "exception" for event in job.events)


def test_init_tracing_installs_an_otlp_exporter() -> None:
    with mock.patch(
        "opentelemetry.exporter.otlp.proto.http.trace_exporter.OTLPSpanExporter"
    ) as exporter:
        assert tracing.init_tracing(
            "http://tempo:4318", service="backend", environment="prod", release="v1.0.0"
        )
    try:
        exporter.assert_called_once()
        assert exporter.call_args.kwargs["endpoint"] == "http://tempo:4318/v1/traces"
        provider = tracing._provider
        assert provider is not None
        resource = provider.resource.attributes  # type: ignore[attr-defined]
        assert resource["service.name"] == "numo9-backend"
        assert resource["service.version"] == "v1.0.0"
        assert resource["deployment.environment"] == "prod"
    finally:
        tracing._provider.shutdown()  # type: ignore[union-attr]
        tracing.configure(None)
