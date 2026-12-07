"""Running a report for a screen or an export (K-01-T11): the **report body**.

``report_body(organisation, report, raw, today=…, layout=None, language=None)`` → the dict the
runner shows and every export renders (K-01-T10):

- ``raw`` — the request's parameters; ``preset`` (K-01-T03: ``this_month`` … ``custom``) fills
  ``date_from``/``date_to`` of a period report from the organisation's financial year, the
  report's own parameters are cleaned by its schema;
- with a ``layout`` (K-01-T08) — its parameters are the defaults, its rows order/labels/text
  blocks are applied and its footnotes printed; a **published** layout answers its stored
  snapshot, never a new run;
- ``header`` (K-01-T06) and the cell notes (K-01-T09) on their rows;
- without a layout, a ``cacheable`` report's run comes from the report cache (K-07-T13,
  ``numo9.reports.cache``) when nothing was posted since the same run.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from typing import Any

from .engine import ReportDefinition
from .models import LayoutStatus, ReportLayout

RUN_OPTIONS = ("preset",)


def _resolve_preset(
    organisation: Any, report: ReportDefinition, params: dict[str, Any], today: dt.date
) -> dict[str, Any]:
    from numo9.orgsettings.service import get_settings
    from numo9.tenancy.context import org_context

    preset = params.pop("preset", None)
    names = {spec.name for spec in report.params}
    if not preset or not {"date_from", "date_to"} <= names:
        return params
    from .engine import ParamSpec
    from .parameters import resolve_range

    date = ParamSpec("date", "date")
    with org_context(organisation):
        settings = get_settings(organisation)
    span = resolve_range(
        str(preset),
        today,
        settings,
        date_from=date.clean(params.get("date_from")),
        date_to=date.clean(params.get("date_to")),
    )
    params["date_from"], params["date_to"] = span.start.isoformat(), span.end.isoformat()
    return params


def report_body(
    organisation: Any,
    report: ReportDefinition,
    raw: Mapping[str, Any] | None = None,
    *,
    today: dt.date,
    layout: ReportLayout | None = None,
    language: str | None = None,
) -> dict[str, Any]:
    """The report's body for the screen, an export or the API — traced as ``report.run``
    (S-04-T07, numo9.ops.tracing)."""
    from numo9.ops.tracing import span

    with span(
        "report.run",
        **{
            "numo9.report": report.id,
            "numo9.org_id": getattr(organisation, "public_id", None),
            "numo9.report.layout": layout is not None,
        },
    ) as current:
        body = _report_body(
            organisation, report, raw, today=today, layout=layout, language=language
        )
        found = body.get("params")
        params: dict[str, Any] = found if isinstance(found, dict) else {}
        for key in ("date_from", "date_to", "date", "as_at", "book"):
            if params.get(key):
                current.set_attribute(f"numo9.report.{key}", str(params[key]))
        return body


def _report_body(
    organisation: Any,
    report: ReportDefinition,
    raw: Mapping[str, Any] | None = None,
    *,
    today: dt.date,
    layout: ReportLayout | None = None,
    language: str | None = None,
) -> dict[str, Any]:
    from opentelemetry.trace import get_current_span as trace_current

    from numo9.ops.tracing import span

    from .header import header_for
    from .layouts import apply_layout
    from .notes import annotate, notes_for

    if layout is not None and layout.status == LayoutStatus.PUBLISHED and layout.snapshot:
        body = dict(layout.snapshot)
        body["layout"] = layout_summary(layout)
        return body
    params: dict[str, Any] = dict(layout.params) if layout is not None else {}
    params.update({k: v for k, v in (raw or {}).items() if v not in (None, "")})
    params = _resolve_preset(organisation, report, params, today)
    if layout is not None:
        with span("report.compute", **{"numo9.report": report.id}):
            result = report.run(organisation, params)
        cleaned = result.params
        body = result.as_dict()
        body["rows"] = [row.as_dict() for row in apply_layout(result, layout.config)]
        body["notes"] = layout.notes
        body["layout"] = layout_summary(layout)
    else:
        # K-07-T13: a ledger-only report's run is cached per parameters (book included) and
        # ledger version.
        from .cache import cached_run

        cleaned = report.clean_params(params)
        computed: list[bool] = []

        def compute() -> dict[str, Any]:
            computed.append(True)
            with span("report.compute", **{"numo9.report": report.id}):
                return report.run(organisation, params).as_dict()

        body = cached_run(organisation, report, cleaned, compute)
        trace_current().set_attribute("numo9.report.cache_hit", not computed)
        body["notes"] = ""
    body["header"] = header_for(
        organisation, report, cleaned, today=today, language=language
    ).as_dict()
    annotate(body, notes_for(organisation, report.id, layout))
    return body


def layout_summary(layout: ReportLayout) -> dict[str, Any]:
    return {
        "id": str(layout.public_id),
        "report": layout.report_id,
        "name": layout.name,
        "status": layout.status,
        "version": layout.version,
        "params": layout.params,
        "config": layout.config,
        "notes": layout.notes,
        "practice": str(layout.practice.public_id) if layout.practice is not None else None,
        "published_at": layout.published_at.isoformat() if layout.published_at else None,
        "updated_at": layout.updated_at.isoformat() if layout.updated_at else None,
    }
