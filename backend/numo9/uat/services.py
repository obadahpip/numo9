"""Rules of the UAT sign-off sheet (T-02-T03).

- ``record_result(row, user, status=…, …)`` — a tester's result. **Passed** only with at least
  one piece of evidence; **failed** only with a defect link (the defect created from the row,
  T-02-T04); **blocked** only with a reason (``client_input`` does not count against GMA);
  ``not_started`` clears tester and time. The tester and time are the caller and now. Every
  change is audited (``uat.row.updated``, before / after).
- ``add_evidence`` / ``remove_evidence`` — a file (A-06 type detection, 25 MB, stored in the
  files bucket under ``uat/<run>/<ref>/…``), pasted text or a link; removing the last evidence of
  a passed row is refused (the row would be passed without evidence).
- ``sign(run, user, name=…, decision=…)`` — the decision-maker's signature: every row needs a
  result; ``signed`` when every row passed (or is blocked waiting for client input, which does
  not count against GMA); otherwise ``accepted_minor`` with the defect list the client accepts
  (Agreement 7.5). Once signed, rows and evidence are read-only.
- ``deemed_acceptance_on(run)`` — the 10th business day after delivery (Agreement 7.4; weekends
  and federal holidays skipped).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import secrets
from collections import Counter
from typing import Any

from django.db import transaction
from django.utils import timezone

from numo9.files.filetypes import detect
from numo9.files.storage import put_bytes, safe_filename
from numo9.i18n.errors import api_error

from . import errors
from .audit import log
from .models import (
    BlockedReason,
    EvidenceKind,
    RowStatus,
    RunStatus,
    UATEvidence,
    UATRow,
    UATRun,
)

MAX_EVIDENCE_BYTES = 25 * 1024 * 1024
DEEMED_AFTER_BUSINESS_DAYS = 10
ROW_FIELDS = ("status", "blocked_reason", "defect_url", "notes")


def is_locked(run: UATRun) -> bool:
    return run.status != RunStatus.OPEN


def _open(run: UATRun) -> None:
    if is_locked(run):
        raise api_error(errors.RUN_SIGNED, run=run.name)


@transaction.atomic
def record_result(row: UATRow, user: Any, **changes: Any) -> UATRow:
    row = UATRow.objects.select_for_update().select_related("run").get(pk=row.pk)
    _open(row.run)
    before = {name: getattr(row, name) for name in ROW_FIELDS}
    for name in ROW_FIELDS:
        if name in changes and changes[name] is not None:
            setattr(row, name, changes[name])
    if row.status != RowStatus.BLOCKED:
        row.blocked_reason = ""
    if row.status == RowStatus.PASSED and not row.evidence.exists():
        raise api_error(errors.EVIDENCE_REQUIRED, ref=row.ref)
    if row.status == RowStatus.FAILED and not row.defect_url:
        raise api_error(errors.DEFECT_REQUIRED, ref=row.ref)
    if row.status == RowStatus.BLOCKED and row.blocked_reason not in BlockedReason.values:
        raise api_error(errors.REASON_REQUIRED, ref=row.ref)
    after = {name: getattr(row, name) for name in ROW_FIELDS}
    if after == before:
        return row
    if after["status"] != before["status"]:  # the result's author and time
        if row.status == RowStatus.NOT_STARTED:
            row.tester, row.tested_at = None, None
        else:
            row.tester, row.tested_at = user, timezone.now()
    row.save()
    log(
        "uat.row.updated",
        row,
        user=user,
        changes={
            name: [before[name], after[name]] for name in ROW_FIELDS if before[name] != after[name]
        },
        meta={"run": str(row.run.public_id), "ref": row.ref},
    )
    return row


def evidence_key(row: UATRow, filename: str) -> str:
    return f"uat/{row.run.public_id}/{row.ref}/{secrets.token_hex(8)}/{safe_filename(filename)}"


@transaction.atomic
def add_evidence(
    row: UATRow,
    user: Any,
    *,
    data: bytes | None = None,
    filename: str = "",
    text: str = "",
    url: str = "",
) -> UATEvidence:
    row = UATRow.objects.select_for_update().select_related("run").get(pk=row.pk)
    _open(row.run)
    evidence = UATEvidence(row=row, created_by=user)
    if data is not None:
        if len(data) > MAX_EVIDENCE_BYTES:
            raise api_error(errors.EVIDENCE_TOO_LARGE)
        found = detect(filename, data)
        if not found.ok:
            raise api_error(errors.EVIDENCE_TYPE, name=filename[:100] or "?")
        evidence.kind = EvidenceKind.FILE
        evidence.filename = filename[:255]
        evidence.content_type = found.stored_type
        evidence.size = len(data)
        evidence.sha256 = hashlib.sha256(data).hexdigest()
        evidence.file_key = evidence_key(row, filename)
        put_bytes(evidence.file_key, data, found.stored_type)
    elif text.strip():
        evidence.kind, evidence.text = EvidenceKind.TEXT, text.strip()
    elif url.strip():
        evidence.kind, evidence.url = EvidenceKind.LINK, url.strip()
    else:
        raise api_error(errors.EVIDENCE_EMPTY)
    evidence.save()
    log(
        "uat.evidence.added",
        row,
        user=user,
        meta={"evidence": str(evidence.public_id), "kind": evidence.kind, "ref": row.ref},
    )
    return evidence


@transaction.atomic
def remove_evidence(evidence: UATEvidence, user: Any) -> None:
    row = UATRow.objects.select_for_update().select_related("run").get(pk=evidence.row_id)
    _open(row.run)
    if row.status == RowStatus.PASSED and row.evidence.count() == 1:
        raise api_error(errors.EVIDENCE_REQUIRED, ref=row.ref)
    log(
        "uat.evidence.removed",
        row,
        user=user,
        meta={"evidence": str(evidence.public_id), "kind": evidence.kind, "ref": row.ref},
    )
    evidence.delete()  # the object stays in storage (audit trail); the row no longer cites it


def progress(rows: Any) -> dict[str, int]:
    counts = Counter(rows.values_list("status", flat=True))
    return {
        "total": sum(counts.values()),
        **{status: counts.get(status, 0) for status in RowStatus.values},
    }


def by_component(run: UATRun) -> list[dict[str, Any]]:
    """Progress per component, in sheet order (the progress rings)."""
    groups: dict[str, Counter[str]] = {}
    for component, status in run.rows.order_by("position").values_list("component", "status"):
        groups.setdefault(component, Counter())[status] += 1
    return [
        {
            "component": component,
            "total": sum(counts.values()),
            **{status: counts.get(status, 0) for status in RowStatus.values},
        }
        for component, counts in groups.items()
    ]


def deemed_acceptance_on(run: UATRun) -> dt.date | None:
    if run.delivered_at is None:
        return None
    from numo9.remittances.schedule import BusinessDays

    return BusinessDays().working_days_after(run.delivered_at, DEEMED_AFTER_BUSINESS_DAYS)


@transaction.atomic
def sign(run: UATRun, user: Any, *, name: str, decision: str, minor_defects: str = "") -> UATRun:
    run = UATRun.objects.select_for_update().get(pk=run.pk)
    _open(run)
    if not name.strip():
        raise api_error(errors.NAME_REQUIRED)
    rows = run.rows.all()
    waiting = rows.filter(status=RowStatus.NOT_STARTED).count()
    if waiting:
        raise api_error(errors.NOT_READY, count=waiting)
    open_rows = (
        rows.filter(status=RowStatus.FAILED).count()
        + rows.filter(status=RowStatus.BLOCKED)
        .exclude(blocked_reason=BlockedReason.CLIENT_INPUT)
        .count()
    )
    if decision == RunStatus.ACCEPTED_MINOR:
        if not minor_defects.strip():
            raise api_error(errors.MINOR_LIST_REQUIRED)
        run.minor_defects = minor_defects.strip()
    else:
        decision = RunStatus.SIGNED
        if open_rows:
            raise api_error(errors.OPEN_DEFECTS, count=open_rows)
    run.status = decision
    run.signed_by, run.signed_name, run.signed_at = user, name.strip(), timezone.now()
    run.save()
    log(
        "uat.run.signed",
        run,
        user=user,
        meta={"decision": decision, "name": run.signed_name, **progress(rows)},
    )
    return run


@transaction.atomic
def update_run(run: UATRun, user: Any, **changes: Any) -> UATRun:
    run = UATRun.objects.select_for_update().get(pk=run.pk)
    _open(run)
    before = {name: getattr(run, name) for name in changes}
    for name, value in changes.items():
        setattr(run, name, value)
    run.save()
    diff = {name: [str(before[name]), str(value)] for name, value in changes.items()}
    log("uat.run.updated", run, user=user, changes=diff)
    return run
