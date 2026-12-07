"""Reading a file's rows into ``ImportRow`` (T-01-T14).

``parse_file(file)`` reads the stored export (dialect of the upload, T-01-T09), maps each row's
cells to fields with the file's confirmed columns (T-01-T12), runs the row schema (T-01-T13)
with the file's date format (T-01-T11) and writes the rows ``CHUNK`` at a time:

- **idempotency key** of a chunk = ``<file SHA-256>:<parse key>:<chunk index>``; each chunk is
  written and recorded in ``ImportFile.parsed_chunks`` in **one transaction**, so a job that dies
  half-way leaves whole chunks behind and the restarted job skips them (and the rows' own unique
  key would refuse duplicates anyway — ``rowstore``);
- **parse key** = hash of the mapping and date format: changing either makes the next parse
  start over (the file's rows are replaced), the same parse twice changes nothing;
- **progress** — ``progress(done, total)`` after every chunk (the A-08 job tray, and the
  "Files checked" notification when the job ends, ``tasks``);
- the file ends ``parsed`` with ``row_stats`` (rows by status) — or ``failed`` when it can't be
  read (the reason in ``row_stats["error"]``).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any

from django.db import transaction

from numo9.imports.parser import ImportFileError

from .dates import DMY, report_date
from .dialect import inspect
from .models import ExportType, FileStatus, ImportFile, ImportRow, RowStatus
from .rowstore import CHUNK, NewRow, insert_chunk
from .schemas import SCHEMAS, parse_row
from .signatures import sheet_score
from .uploads import read_bytes

Progress = Callable[[int, int], None]


def parse_key(file: ImportFile) -> str:
    material = json.dumps(
        {"columns": file.columns, "date_format": file.date_format, "type": file.export_type},
        sort_keys=True,
    )
    return hashlib.sha256(material.encode()).hexdigest()[:32]


def chunk_key(file: ImportFile, key: str, index: int) -> str:
    return f"{file.sha256}:{key}:{index}"


def _reset(file: ImportFile, key: str) -> None:
    """A new parse (mapping or date format changed): the old rows go."""
    ImportRow.objects.filter(batch_id=file.batch_id, file=file).delete()
    file.parse_key, file.parsed_chunks, file.row_stats = key, [], {}
    file.save(update_fields=["parse_key", "parsed_chunks", "row_stats", "updated_at"])


def _new_row(file: ImportFile, number: int, cells: dict[str, str]) -> NewRow:
    values = {file.columns[h]: v for h, v in cells.items() if file.columns.get(h)}
    outcome = parse_row(file.export_type, values, file.date_format or DMY)
    return NewRow(number, cells, outcome.parsed, outcome.status, outcome.messages)


def count_rows(file: ImportFile) -> dict[str, int]:
    counts = dict.fromkeys(RowStatus.values, 0)
    for status in RowStatus.values:
        counts[status] = ImportRow.objects.filter(
            batch_id=file.batch_id, file=file, status=status
        ).count()
    return counts


def parse_file(file: ImportFile, progress: Progress | None = None) -> dict[str, Any]:
    if file.export_type not in SCHEMAS or not file.columns:
        raise ValueError("Confirm the file's type and columns before reading its rows.")
    key = parse_key(file)
    if file.parse_key != key:
        _reset(file, key)
    ImportFile.objects.filter(pk=file.pk).update(status=FileStatus.PARSING)
    try:
        found = inspect(
            read_bytes(file), file.name, sheet=file.sheet or None, score_sheet=sheet_score
        )
    except ImportFileError as error:
        file.status = FileStatus.FAILED
        file.row_stats = {"error": {"code": error.code, "detail": " ".join(error.messages)}}
        file.save(update_fields=["status", "row_stats", "updated_at"])
        return dict(file.row_stats)
    records = found.records()
    total = len(records)
    if file.as_at is None:
        file.as_at = report_date(found.title_rows)  # T-01-T33: the report's "as at"
        if file.as_at is not None:
            file.save(update_fields=["as_at", "updated_at"])
    done = set(file.parsed_chunks)
    for index, start in enumerate(range(0, total, CHUNK)):
        this = chunk_key(file, key, index)
        if this not in done:
            rows = [_new_row(file, n, cells) for n, cells in records[start : start + CHUNK]]
            with transaction.atomic():
                insert_chunk(file, rows)
                file.parsed_chunks = [*file.parsed_chunks, this]
                file.save(update_fields=["parsed_chunks", "updated_at"])
            done.add(this)
        if progress is not None:
            progress(min(start + CHUNK, total), total)
    file.row_stats = count_rows(file)
    file.status = FileStatus.PARSED
    file.row_count = total
    file.save(update_fields=["row_stats", "status", "row_count", "updated_at"])
    return dict(file.row_stats)


def unknown(file: ImportFile) -> bool:
    return file.export_type == ExportType.UNKNOWN
