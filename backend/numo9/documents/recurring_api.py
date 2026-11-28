"""The shared parts of the recurring documents' APIs (D-04-T07 recurring invoices, E-03-T07
recurring bills): one behaviour, learnt once, for the list tabs, the next-run rule, pause /
resume, the history page and the schedule panel. Each app keeps its own serializer, header
fields and document payloads; the rules live here.

- ``status_of(template)`` — ``active`` / ``paused`` / ``ended`` (``next_run`` is ``None``);
  ``status_filter(text)`` / ``by_status(items, wanted)`` — the list's ``status`` parameter;
- ``run_counts(run_model, template)`` — the runs per run status (created, skipped);
- ``next_run_from(generator, run_model, template, today)`` — the first occurrence from today on,
  after the latest date that already ran (a template that started in the past doesn't generate
  the dates before today; a resumed one starts again from today);
- ``set_paused(template, paused, next_run)`` — pause / resume;
- ``history_page(runs, page, document_row)`` — the runs, newest first, 50 a page;
- ``schedule_dates(data, today)`` — the next dates of an unsaved schedule (the editor's schedule
  panel), on the recurring-journal engine;
- ``invalid(error)`` — a Django ``ValidationError`` as the 400 body (field messages and ``code``).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.utils.translation import gettext as _
from rest_framework import serializers, status
from rest_framework.response import Response

from numo9.documents.models import RecurringRunStatus
from numo9.ledger import recurring as engine

STATUSES = ("active", "paused", "ended")
PREVIEW_DATES = 6
SCHEDULE_MAX = 24
PAGE_SIZE = 50


def status_of(template: Any) -> str:
    if template.next_run is None:
        return "ended"
    return "paused" if template.paused else "active"


def status_filter(text: str | None) -> list[str]:
    wanted = [s.strip() for s in (text or "").split(",") if s.strip()]
    return [s for s in wanted if s in STATUSES]


def by_status(items: Any, wanted: list[str]) -> Any:
    match = Q()
    for name in wanted:
        if name == "ended":
            match |= Q(next_run__isnull=True)
        elif name == "paused":
            match |= Q(next_run__isnull=False, paused=True)
        else:
            match |= Q(next_run__isnull=False, paused=False)
    return items.filter(match)


def status_counts(items: Any) -> dict[str, int]:
    return {name: by_status(items, [name]).count() for name in STATUSES}


def with_run_counts(items: Any) -> Any:
    """The list's ``generated`` / ``skipped`` per template, in the list's query."""
    return items.annotate(
        generated=Count("runs", filter=Q(runs__status=RecurringRunStatus.CREATED)),
        skipped=Count("runs", filter=Q(runs__status=RecurringRunStatus.SKIPPED)),
    )


def run_counts(run_model: Any, template: Any) -> dict[str, int]:
    rows = dict(
        run_model.objects.filter(template=template)
        .values_list("status")
        .annotate(n=Count("pk"))
        .values_list("status", "n")
    )
    return {key: rows.get(key, 0) for key in RecurringRunStatus.values}


def generated_skipped(run_model: Any, template: Any) -> tuple[int, int]:
    generated = getattr(template, "generated", None)
    skipped = getattr(template, "skipped", None)
    if generated is None or skipped is None:
        counts = run_counts(run_model, template)
        generated, skipped = counts["created"], counts["skipped"]
    return generated, skipped


def next_run_from(generator: Any, run_model: Any, template: Any, today: dt.date) -> dt.date | None:
    """The first occurrence from ``today`` on, after the latest date that already ran."""
    after = today - dt.timedelta(days=1)
    done = (
        run_model.objects.filter(template=template)
        .order_by("-occurrence_date")
        .values_list("occurrence_date", flat=True)
        .first()
    )
    if done is not None:
        after = max(after, done)
    upcoming = generator.schedule(template, after=after, limit=1)
    return upcoming[0] if upcoming else None


def set_paused(
    model: Any, template: Any, paused: bool, next_run: Callable[[Any], dt.date | None]
) -> Any:
    """Pause or resume (resuming recomputes the next run from today); returns the locked row."""
    with transaction.atomic():
        locked = model.objects.select_for_update().get(pk=template.pk)
        locked.paused = paused
        if not paused and locked.next_run is not None:
            locked.next_run = next_run(locked)
        locked.save()
    return locked


def page_of(raw: Any) -> int:
    text = str(raw or "1")
    return int(text) if text.isdigit() and int(text) > 0 else 1


def history_page(
    run_model: Any,
    template: Any,
    raw_page: Any,
    document_key: str,
    document_row: Callable[[Any], dict[str, Any]],
) -> dict[str, Any]:
    runs = run_model.objects.filter(template=template).select_related(
        "document", "document__organisation"
    )
    page = page_of(raw_page)
    total = runs.count()
    chunk = runs.order_by("-occurrence_date", "-pk")[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
    return {
        "count": total,
        "page": page,
        "pages": max(1, -(-total // PAGE_SIZE)),
        "counts": run_counts(run_model, template),
        "results": [
            {
                "date": run.occurrence_date.isoformat(),
                "status": run.status,
                "code": run.code,
                "message": run.message,
                "version": run.template_version,
                document_key: None if run.document is None else document_row(run.document),
            }
            for run in chunk
        ],
    }


class ScheduleSerializer(serializers.Serializer[Any]):
    rrule = serializers.CharField(max_length=500)
    start_date = serializers.DateField()
    end_date = serializers.DateField(required=False, allow_null=True, default=None)
    count = serializers.IntegerField(
        required=False, default=PREVIEW_DATES, min_value=1, max_value=SCHEDULE_MAX
    )


def invalid(error: DjangoValidationError) -> Response:
    errors: dict[str, Any] = {}
    items = error.error_dict.items() if hasattr(error, "error_dict") else [("detail", error)]
    for name, found in items:
        found = found if isinstance(found, list) else found.error_list
        errors[name] = [str(m) for item in found for m in item.messages]
        code = next((item.code for item in found if item.code), None)
        if code:
            errors.setdefault("code", code)
    return Response(errors, status=status.HTTP_400_BAD_REQUEST)


def schedule_response(data: dict[str, Any], today: dt.date, prefix: str) -> Response:
    """The schedule panel's dates (``prefix`` names the refusal: ``sales.recurring`` …)."""
    start, end = data["start_date"], data.get("end_date")
    if end is not None and end < start:
        return Response(
            {
                "end_date": [_("The end date is before the start date.")],
                "code": f"{prefix}.end_before_start",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        dates = engine.occurrences(
            data["rrule"],
            start,
            end,
            after=max(today, start) - dt.timedelta(days=1),
            limit=data["count"],
        )
    except DjangoValidationError as error:
        return invalid(error)
    return Response({"dates": [d.isoformat() for d in dates]})


def check_occurrence(generator: Any, template: Any, raw: str | None, prefix: str) -> Any:
    """The preview's date: ``raw`` when it is one of the schedule's dates (else a 400
    ``Response``), the next run when none is asked."""
    if not raw:
        return template.next_run
    day = serializers.DateField().to_internal_value(raw)
    found = generator.schedule(template, after=day - dt.timedelta(days=1), limit=1)
    if found != [day]:
        return Response(
            {
                "code": f"{prefix}.not_an_occurrence",
                "detail": _("%(date)s isn't one of the schedule's dates.")
                % {"date": day.isoformat()},
            },
            status=status.HTTP_400_BAD_REQUEST,
        )
    return day


def upcoming(generator: Any, template: Any, today: dt.date) -> list[str]:
    after = (template.next_run or today) - dt.timedelta(days=1)
    return [d.isoformat() for d in generator.schedule(template, after=after, limit=PREVIEW_DATES)]
