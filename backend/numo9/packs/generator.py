"""The pack generator (K-06-T06): a pack run in the background, one PDF.

``start_generation(definition, user=…, date_from=…, date_to=…, book=…)`` creates the ``PackRun``
(queued; the definition's sections and options copied, the period resolved — given dates, else
the definition's period preset on the organisation's financial year, K-01-T03) and starts the job
``numo9.packs.generate`` (A-08 ``start_job``, keyed by the run: never generated twice; progress in
the job tray). The job calls ``generate(run)``:

1. **legal name** — the organisation's legal name is required (gap #55, K-01): without it the
   run fails with ``packs.legal_name_required``;
2. **collect** — every section rendered by its registered type (``numo9.packs.sections``) into
   JSON content. With ``PACKS_RENDER_WORKERS`` > 1 (default 4) the sections are rendered **in
   parallel** threads, each with its own database connection and the organisation's tenant
   context; the ledger version (K-07-T13) is read before and after: if anything was posted in
   between, the sections are collected again **sequentially in one repeatable-read snapshot**
   (``reports.aggregation.snapshot``), so a pack never mixes two ledger states. Inside an atomic
   block (a request transaction, the tests) collection is sequential in the caller's transaction;
3. **render** — one WeasyPrint PDF from the content (``rendering.render_pack_pdf``), Letter, 1 in
   margins, "Draft — not for distribution" on every page (K-06-T07);
4. **store** — the file in object storage (``files.storage``), its name, size, SHA-256 and page
   count, ``snapshot_at`` (when collection started), the ledger version, the duration.

A section that can't render (no published engagement template, a report refusing its parameters)
fails the run with its code and message; nothing is half-written.
"""

from __future__ import annotations

import contextvars
import datetime as dt
import hashlib
import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.jobs.queues import REPORTS
from numo9.jobs.runtime import current_job, org_job, report_progress, start_job
from numo9.tenancy.context import org_context

from .models import PackDefinition, PackRun, RunStatus
from .sections import SectionContext, registry

JOB = "numo9.packs.generate"
DEFAULT_WORKERS = 4


class PackFailed(Exception):
    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.code = code


def resolve_params(
    definition: PackDefinition,
    *,
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    book: str | None = None,
    today: dt.date | None = None,
) -> dict[str, Any]:
    from numo9.orgsettings.service import get_settings
    from numo9.reports.parameters import resolve_range

    defaults = definition.default_params or {}
    if date_from is None or date_to is None:
        span = resolve_range(
            str(defaults.get("period") or "last_financial_year"),
            today or timezone.localdate(),
            get_settings(definition.organisation),
        )
        date_from, date_to = date_from or span.start, date_to or span.end
    chosen = book or defaults.get("book") or "accounting"
    if chosen not in ("accounting", "tax"):
        raise ValueError(_("The book is accounting or tax."))
    if date_from > date_to:
        raise ValueError(_("The period ends before it starts."))
    return {"date_from": date_from.isoformat(), "date_to": date_to.isoformat(), "book": chosen}


def start_generation(
    definition: PackDefinition,
    *,
    user: Any = None,
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    book: str | None = None,
) -> PackRun:
    person = user if getattr(user, "is_authenticated", False) else None
    with org_context(definition.organisation), transaction.atomic():
        run: PackRun = PackRun.objects.create(
            organisation=definition.organisation,
            definition=definition,
            params=resolve_params(definition, date_from=date_from, date_to=date_to, book=book),
            sections=list(definition.sections),
            options=dict(definition.options),
            created_by=person,
        )
        job = start_job(
            generate_pack_job,
            organisation=definition.organisation,
            key=str(run.public_id),
            created_by=person,
            run=str(run.public_id),
        )
        PackRun.objects.filter(pk=run.pk).update(job_run=job)
        run.job_run = job
    return run


def _params(run: PackRun) -> dict[str, Any]:
    return {
        "date_from": dt.date.fromisoformat(run.params["date_from"]),
        "date_to": dt.date.fromisoformat(run.params["date_to"]),
        "book": run.params.get("book") or "accounting",
    }


def _render_section(run: PackRun, section: dict[str, Any], language: str) -> dict[str, Any]:
    kind = registry.get(section["key"])
    content = kind.render(
        SectionContext(
            organisation=run.organisation,
            params=_params(run),
            options=kind.clean_options(section.get("options")),
            language=language,
        )
    ).as_dict()
    if section.get("title"):
        content["title"] = section["title"]
    return {"id": section.get("id"), "key": section["key"], **content}


def _in_thread(run: PackRun, section: dict[str, Any], language: str) -> dict[str, Any]:
    try:
        with org_context(run.organisation):
            return _render_section(run, section, language)
    finally:
        connection.close()


def workers() -> int:
    return max(1, int(getattr(settings, "PACKS_RENDER_WORKERS", DEFAULT_WORKERS)))


def collect(run: PackRun, language: str = "en-ca") -> tuple[list[dict[str, Any]], str]:
    """Every section's content and the ledger version it was read at (module docstring)."""
    from numo9.reports.aggregation import snapshot
    from numo9.reports.cache import ledger_version

    sections = list(run.sections)
    before = ledger_version(run.organisation)
    if workers() > 1 and len(sections) > 1 and not connection.in_atomic_block:
        with ThreadPoolExecutor(max_workers=min(workers(), len(sections))) as pool:
            futures = [
                pool.submit(contextvars.copy_context().run, _in_thread, run, s, language)
                for s in sections
            ]
            contents = [future.result() for future in futures]
        if ledger_version(run.organisation) == before:
            return contents, before
    with org_context(run.organisation), snapshot():
        version = ledger_version(run.organisation)
        contents = []
        for done, section in enumerate(sections, start=1):
            contents.append(_render_section(run, section, language))
            if current_job() is not None:
                report_progress(done, len(sections))
    return contents, version


def _cover(run: PackRun, language: str) -> dict[str, Any]:
    from numo9.orgsettings.service import get_settings

    from .placeholders import long_date
    from .templates import serving_practices

    settings_row = get_settings(run.organisation)
    params = _params(run)
    practices = serving_practices(run.organisation)
    options = run.options or {}
    period = _("%(start)s to %(end)s") % {
        "start": long_date(params["date_from"], language),
        "end": long_date(params["date_to"], language),
    }
    return {
        "title": options.get("title") or run.definition.name,
        "subtitle": options.get("subtitle") or "",
        "legal_name": str(settings_row.legal_name or ""),
        "display_name": run.organisation.name,
        "period_label": period,
        "book_label": str(_("Tax book") if params["book"] == "tax" else _("Accounting book")),
        "practice_name": practices[0].name
        if practices and options.get("branding", "practice") == "practice"
        else "",
    }


def jsonable(value: Any) -> Any:
    """The content as stored (dates and amounts as strings): what the PDF is rendered from, now
    and when the run is published."""
    import json

    from django.core.serializers.json import DjangoJSONEncoder

    return json.loads(json.dumps(value, cls=DjangoJSONEncoder))


def file_name(run: PackRun) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", run.definition.name.lower()).strip("-") or "pack"
    return f"{base}-{run.params.get('date_to', '')}.pdf"


def store(run: PackRun, pdf: bytes) -> None:
    from numo9.files import storage

    name = file_name(run)
    key = storage.new_key(run.organisation, name)
    storage.put_bytes(key, pdf, "application/pdf")
    run.file_key, run.file_name, run.file_size = key, name, len(pdf)
    run.sha256 = hashlib.sha256(pdf).hexdigest()


def generate(run: PackRun, language: str = "en-ca") -> PackRun:
    """Collect, render and store one run (module docstring); returns it, succeeded or failed."""
    from numo9.orgsettings.service import get_settings

    from .builtin_sections import SectionUnavailable
    from .rendering import page_count, render_pack_pdf

    started = time.monotonic()
    with org_context(run.organisation):
        run.status, run.error, run.error_code = RunStatus.RUNNING, "", ""
        run.save()
        try:
            if not (get_settings(run.organisation).legal_name or "").strip():
                raise PackFailed(
                    _(
                        "The organisation's legal name is missing: add it in the organisation "
                        "settings, then generate the pack again."
                    ),
                    code="packs.legal_name_required",
                )
            snapshot_at = timezone.now()
            contents, version = collect(run, language)
            content = jsonable(
                {"cover": _cover(run, language), "sections": contents, "language": language}
            )
            pdf = render_pack_pdf(content, run.options or {}, draft=True, language=language)
            store(run, pdf)
            run.content, run.snapshot_at, run.ledger_version = content, snapshot_at, version
            run.page_count = page_count(pdf)
            run.status = RunStatus.SUCCEEDED
        except PackFailed as error:
            run.status, run.error_code, run.error = RunStatus.FAILED, error.code, str(error)
        except SectionUnavailable as error:
            run.status, run.error_code, run.error = RunStatus.FAILED, error.code, str(error)
        except Exception as error:  # a report refusing its parameters, a renderer bug…
            from numo9.reports.engine import ReportError

            if not isinstance(error, ReportError | KeyError | ValueError):
                raise
            run.status, run.error = RunStatus.FAILED, str(error)
            run.error_code = getattr(error, "code", "") or "packs.section.failed"
        run.duration_ms = int((time.monotonic() - started) * 1000)
        run.save()
    return run


@org_job(name=JOB, queue=REPORTS, max_retries=2, atomic=False)
def generate_pack_job(*, org_id: str, run: str) -> dict[str, Any]:
    from numo9.jobs.runtime import set_result_url

    found = PackRun._base_manager.select_related("organisation", "definition").get(public_id=run)
    if found.status == RunStatus.SUCCEEDED:  # a redelivery after success
        return {"status": found.status, "pages": found.page_count}
    done = generate(found)
    set_result_url(f"/o/{org_id}/reports/packs/{done.definition.public_id}?run={done.public_id}")
    return {"status": done.status, "pages": done.page_count, "error": done.error_code}
