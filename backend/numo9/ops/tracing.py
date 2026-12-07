"""OpenTelemetry traces of report runs and background jobs (S-04-T07).

``span(name, **attributes)`` opens a span on Numo9's tracer. Without configuration it is the
OpenTelemetry API's no-op (dev, tests, any process with no collector) — nothing is recorded or
sent. ``init_tracing`` (deployed settings, when ``OTEL_EXPORTER_OTLP_ENDPOINT`` is set) installs
a ``TracerProvider`` that batches spans to the collector over OTLP/HTTP — Grafana Tempo in the
monitoring stack — with the service name, release and environment as resource attributes and a
parent-based ratio sampler (``NUMO9_OTEL_SAMPLE_RATIO``, default 1.0: every report run).

What is traced:

- ``report.run`` — every report run (``numo9.reports.runner.report_body``: screen, export, API),
  with the report id, the organisation's public id, the period (``from`` / ``to`` when the report
  has them), whether a saved layout was used, and a child span ``report.compute`` for the
  engine's work (absent on a cache hit — the ``numo9.report.cache_hit`` attribute says so);
- ``job <task name>`` — every background job delivery (``numo9.jobs.runtime.execute``): imports
  (``numo9.imports.apply``, bank statement imports, Xero migration), report exports and the rest,
  with job id, task, queue, attempt and organisation; a failure records the exception and an
  error status.

Attributes never hold personal data: ids are public UUIDs, never names, emails or amounts.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from opentelemetry import trace
from opentelemetry.trace import Span, Status, StatusCode, Tracer, TracerProvider

TRACER_NAME = "numo9"
_provider: TracerProvider | None = None


def configure(provider: TracerProvider | None) -> None:
    """Use ``provider`` for Numo9's spans (``None``: the global, normally no-op, provider)."""
    global _provider
    _provider = provider


def tracer() -> Tracer:
    if _provider is not None:
        return _provider.get_tracer(TRACER_NAME)
    return trace.get_tracer(TRACER_NAME)


def _clean(attributes: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value if isinstance(value, bool | int | float) else str(value)
        for key, value in attributes.items()
        if value is not None and value != ""
    }


@contextmanager
def span(name: str, **attributes: Any) -> Iterator[Span]:
    """A span named ``name``; an exception is recorded on it and re-raised."""
    with tracer().start_as_current_span(
        name, attributes=_clean(attributes), record_exception=False, set_status_on_exception=False
    ) as current:
        try:
            yield current
        except BaseException as exc:
            current.record_exception(exc)
            current.set_status(Status(StatusCode.ERROR, type(exc).__name__))
            raise


def init_tracing(
    endpoint: str,
    *,
    service: str,
    environment: str,
    release: str | None = None,
    sample_ratio: float = 1.0,
) -> bool:
    """Send spans to the OTLP/HTTP collector at ``endpoint`` (empty: tracing off)."""
    if not endpoint:
        return False
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider as SdkTracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased

    resource = Resource.create(
        {
            "service.name": f"numo9-{service}",
            "service.version": release or "unknown",
            "deployment.environment": environment,
        }
    )
    provider = SdkTracerProvider(
        resource=resource, sampler=ParentBased(TraceIdRatioBased(sample_ratio))
    )
    exporter = OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces", timeout=5)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    configure(provider)
    return True
