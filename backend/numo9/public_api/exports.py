"""Full-ledger export (W-01-T20, gap-48 — Xero has no generic ledger export).

``POST /exports/ledger`` ``{book, date_from?, date_to?, format: jsonl|csv}`` creates a
``LedgerExport`` and starts the A-08 job ``numo9.public_api.ledger_export`` (once per request:
an ``Idempotency-Key`` replays the same export). The job writes **every line of every posted or
reversed journal** of the book (``line_books``: lines of ``both`` + the book — the trial
balance's rule) dated in the range, oldest first, to object storage under the organisation's
prefix, with the row count, Σ debit, Σ credit and the file's SHA-256.

``GET /exports/ledger/{id}`` shows the status and, once ready, a **signed download URL** valid
24 hours (``/api/public/v1/exports/download/<token>`` — the token is the credential, so a
script can hand it to a downloader); after 24 hours the URL answers 410 and the daily purge
removes the file.

Columns (JSON Lines keys / CSV header): journal_id, journal_number, date, status, line_no,
account_id, account_code, account_name, account_type, book, debit, credit, description,
contact_id, tax_code, currency, foreign_amount, tracking (JSON). Summing debit − credit per
account up to a date gives the trial balance of that date — the export ties to the TB.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
from collections.abc import Iterator
from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.core import signing
from django.utils import timezone

from numo9.jobs.queues import IO
from numo9.jobs.runtime import org_job, report_progress

from .models import ExportFormat, ExportStatus, LedgerExport

TTL = timedelta(hours=24)
SALT = "numo9.public_api.ledger_export"
COLUMNS = (
    "journal_id",
    "journal_number",
    "date",
    "status",
    "line_no",
    "account_id",
    "account_code",
    "account_name",
    "account_type",
    "book",
    "debit",
    "credit",
    "description",
    "contact_id",
    "tax_code",
    "currency",
    "foreign_amount",
    "tracking",
)
MIME = {ExportFormat.JSONL: "application/x-ndjson", ExportFormat.CSV: "text/csv"}


def _lines(export: LedgerExport) -> Any:
    from numo9.ledger.balances import line_books
    from numo9.ledger.models import JournalLine, JournalStatus

    rows = JournalLine.objects.filter(
        entry__status__in=[JournalStatus.POSTED, JournalStatus.REVERSED],
        entry__deleted_at__isnull=True,
        book__in=line_books(export.book),
        entry__date__lte=export.date_to,
    )
    if export.date_from is not None:
        rows = rows.filter(entry__date__gte=export.date_from)
    return rows.select_related("entry", "account", "contact").order_by(
        "entry__date", "entry__number", "entry_id", "line_no"
    )


def _record(line: Any) -> dict[str, Any]:
    entry = line.entry
    return {
        "journal_id": str(entry.public_id),
        "journal_number": entry.number,
        "date": entry.date.isoformat(),
        "status": entry.status,
        "line_no": line.line_no,
        "account_id": str(line.account.public_id),
        "account_code": line.account.code,
        "account_name": line.account.name,
        "account_type": line.account.type,
        "book": line.book,
        "debit": f"{line.debit:.2f}",
        "credit": f"{line.credit:.2f}",
        "description": line.description,
        "contact_id": str(line.contact.public_id) if line.contact else None,
        "tax_code": line.tax_code,
        "currency": line.currency,
        "foreign_amount": None if line.foreign_amount is None else f"{line.foreign_amount:.2f}",
        "tracking": dict(line.tracking or {}),
    }


def render(export: LedgerExport, records: Iterator[dict[str, Any]]) -> bytes:
    out = io.StringIO()
    if export.format == ExportFormat.CSV:
        writer = csv.DictWriter(out, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        for record in records:
            writer.writerow({**record, "tracking": json.dumps(record["tracking"], sort_keys=True)})
    else:
        for record in records:
            out.write(json.dumps(record, sort_keys=False, ensure_ascii=False) + "\n")
    return out.getvalue().encode("utf-8")


def build(export: LedgerExport) -> LedgerExport:
    """Write the file and the summary (the job's body; also callable inline)."""
    from numo9.files import storage

    export.status = ExportStatus.RUNNING
    export.save(update_fields=["status", "updated_at"])
    debit = credit = Decimal("0")
    count = 0

    def records() -> Iterator[dict[str, Any]]:
        nonlocal debit, credit, count
        for line in _lines(export).iterator(chunk_size=2000):
            debit += line.debit
            credit += line.credit
            count += 1
            if count % 5000 == 0:
                report_progress(count, None, "")
            yield _record(line)

    data = render(export, records())
    key = storage.new_key(
        export.organisation, f"ledger-{export.book}-{export.date_to}.{export.format}"
    )
    storage.put_bytes(key, data, MIME[ExportFormat(export.format)])
    now = timezone.now()
    export.file_key = key
    export.rows = count
    export.total_debit = debit
    export.total_credit = credit
    export.sha256 = hashlib.sha256(data).hexdigest()
    export.status = ExportStatus.READY
    export.completed_at = now
    export.expires_at = now + TTL
    export.save()
    return export


@org_job(name="numo9.public_api.ledger_export", queue=IO)
def ledger_export_job(*, export_id: str, **_: Any) -> dict[str, Any]:
    export = LedgerExport.objects.get(public_id=export_id)
    try:
        done = build(export)
    except Exception as exc:
        LedgerExport.objects.filter(pk=export.pk).update(
            status=ExportStatus.FAILED, error=str(exc)[:2000]
        )
        raise
    return {"rows": done.rows, "sha256": done.sha256}


def start(
    organisation: Any,
    *,
    book: str,
    date_from: dt.date | None,
    date_to: dt.date,
    fmt: str,
    credential_id: str,
    user: Any,
) -> LedgerExport:
    from numo9.jobs.runtime import start_job

    export: LedgerExport = LedgerExport.objects.create(
        organisation=organisation,
        book=book,
        date_from=date_from,
        date_to=date_to,
        format=fmt,
        credential_id=credential_id,
        created_by=user,
    )
    start_job(
        ledger_export_job,
        organisation=organisation,
        key=f"ledger-export:{export.public_id}",
        created_by=user,
        export_id=str(export.public_id),
    )
    return export


def download_token(export: LedgerExport) -> str:
    return signing.dumps(
        {"e": str(export.public_id), "o": str(export.organisation.public_id)}, salt=SALT
    )


def read_token(token: str) -> dict[str, str] | None:
    try:
        value = signing.loads(token, salt=SALT, max_age=TTL)
    except signing.BadSignature:  # includes SignatureExpired
        return None
    return value if isinstance(value, dict) else None


def purge_expired(organisation: Any) -> int:
    """Remove files of exports past their 24 hours; the rows stay (status expired)."""
    from numo9.files import storage
    from numo9.tenancy.context import org_context

    count = 0
    with org_context(organisation):
        old = LedgerExport.objects.filter(status=ExportStatus.READY, expires_at__lte=timezone.now())
        for export in old:
            storage.delete_object(export.file_key)
            export.status = ExportStatus.EXPIRED
            export.file_key = ""
            export.save(update_fields=["status", "file_key", "updated_at"])
            count += 1
    return count
