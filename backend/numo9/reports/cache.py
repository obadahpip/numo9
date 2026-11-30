"""Report result cache (K-07-T13, ADR-0008 §6): a report run is cached under
``(organisation, report, cleaned parameters — the book among them —, language, ledger version)``.

- Only reports that read nothing but the ledger and the chart opt in (``ReportDefinition
  .cacheable``): the trial balance, the statements and the book reconciliation. Reports over
  documents (aged, tax, control) always run.
- The **ledger version** is read from the database, not kept by signals: the number of posted
  and reversed journals of the organisation (and of the reversed ones), the highest of their ids
  and their last change, the chart version (C-01-T07: an account renamed or renumbered) and the
  settings' last change (the fiscal year the statements roll on). Any posting, reversal, import or
  wipe — through the engine, a bulk update or raw SQL — changes it, so a stale result can't be
  served; one indexed aggregate per run.
- The **book** is a parameter like any other, so the accounting book's result is never served for
  the tax book (or side by side) and back.
- Values are the run's ``as_dict()`` body; the header and the cell notes are added by the runner
  after (they change without a posting).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any

from django.core.cache import cache
from django.db.models import Count, Max, Q
from django.utils import translation

TIMEOUT = 60 * 60  # an hour: the version changes with every posting anyway


def ledger_version(organisation: Any) -> str:
    """The organisation's ledger version (module docstring)."""
    from numo9.ledger.cache import chart_version
    from numo9.ledger.models import LOCKED_STATUSES, JournalEntry, JournalStatus
    from numo9.orgsettings.models import OrganisationSettings

    found = JournalEntry._base_manager.filter(
        organisation=organisation, status__in=sorted(LOCKED_STATUSES)
    ).aggregate(
        count=Count("pk"),
        reversed=Count("pk", filter=Q(status=JournalStatus.REVERSED)),
        last=Max("pk"),
        changed=Max("updated_at"),
    )
    changed = found["changed"].isoformat() if found["changed"] is not None else ""
    settings = (
        OrganisationSettings._base_manager.filter(organisation=organisation)
        .values_list("updated_at", flat=True)
        .first()
    )
    configured = settings.isoformat() if settings is not None else ""
    chart = chart_version(organisation.pk)
    counts = f"{found['count']}.{found['reversed']}.{found['last'] or 0}"
    return f"{counts}.{changed}.{chart}.{configured}"


def _encode(value: Any) -> Any:
    return value.isoformat() if hasattr(value, "isoformat") else value


def cache_key(organisation: Any, report_id: str, params: dict[str, Any], version: str) -> str:
    """The key of a run: parameters (book included) hashed, language and version in clear."""
    encoded = json.dumps({k: _encode(v) for k, v in sorted(params.items())}, sort_keys=True)
    digest = hashlib.sha256(encoded.encode()).hexdigest()[:32]
    book = params.get("book", "")
    language = translation.get_language() or ""
    return f"reports:run:{organisation.pk}:{report_id}:{book}:{language}:{version}:{digest}"


def cached_run(
    organisation: Any, report: Any, params: dict[str, Any], run: Callable[[], dict[str, Any]]
) -> dict[str, Any]:
    """``run()``'s body, from the cache when the same run was made at the same ledger version.
    ``params`` are the report's cleaned parameters."""
    if not getattr(report, "cacheable", False):
        return run()
    key = cache_key(organisation, report.id, params, ledger_version(organisation))
    found = cache.get(key)
    if found is not None:
        return dict(found)
    body = run()
    cache.set(key, body, TIMEOUT)
    return body
