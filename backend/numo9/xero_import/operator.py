"""Operator-run migrations (T-01-T51): what the wizard does, from a folder of exports.

``import_directory(organisation, directory, conversion_date=…, user=…, dry_run=…,
accept_suggestions=…)`` — the active batch of the organisation (one started at the conversion
date when there is none); every CSV / XLSX of the folder uploaded as in the wizard (A-06
storage, virus scan, duplicate refusal — ``uploads.add_file``) and checked (type, encoding, date
format, report date — ``inspection.inspect_upload``); its detected columns confirmed
(``columns.confirm_columns`` with the suggestions) and its rows read (``parsing.parse_file``);
the mapping decisions built (``review.build_decisions``) and, with ``accept_suggestions``, every
pending one accepted (one by one, audited — for an operator who reviewed them with the client
beforehand); the dry run; then — unless ``dry_run`` or while the dry run has rejects — the import
(``importer.run_import``) and the tie-out. Returns a summary the commands print, with the
seconds each stage took and the parser's rows per second (``seconds`` — the T-01-T56
benchmark reads them).
"""

from __future__ import annotations

import datetime as dt
import time
from pathlib import Path
from typing import Any

from django.db import transaction

from numo9.tenancy.context import org_context

from .batches import active_batch, start_batch
from .columns import confirm_columns, suggest_columns
from .decisions import decide
from .dialect import inspect
from .dryrun import run_dry_run
from .inspection import inspect_upload
from .models import Decision, ExportType, ImportBatch, MappingDecision
from .parsing import parse_file
from .review import build_decisions
from .signatures import sheet_score
from .uploads import add_file

EXTENSIONS = (".csv", ".xlsx", ".xls", ".txt")


def batch_for(organisation: Any, conversion_date: dt.date | None, user: Any) -> ImportBatch:
    found = active_batch()
    if found is not None:
        return found
    if conversion_date is None:
        raise ValueError("Give --conversion-date: the organisation has no import in progress.")
    return start_batch(organisation, conversion_date, user=user)


def load_files(batch: ImportBatch, directory: Path, user: Any) -> list[dict[str, Any]]:
    loaded = []
    for path in sorted(directory.iterdir()):
        if not path.is_file() or path.suffix.lower() not in EXTENSIONS:
            continue
        data = path.read_bytes()
        file = add_file(batch, path.name, data, user=user)
        check = inspect_upload(file, data)
        if file.export_type in (ExportType.UNKNOWN, "") or "error" in check:
            loaded.append({"file": path.name, "type": "unknown", "rows": 0})
            continue
        found = inspect(data, path.name, score_sheet=sheet_score)
        kind, suggestions, _profile = suggest_columns(file.export_type, list(found.headers))
        confirm_columns(file, {s.header: s.field for s in suggestions}, export_type=kind, user=user)
        file.refresh_from_db()
        started = time.perf_counter()
        stats = parse_file(file)
        seconds = time.perf_counter() - started
        loaded.append(
            {"file": path.name, "type": file.export_type, "rows": stats, "parse_seconds": seconds}
        )
    return loaded


def import_directory(
    organisation: Any,
    directory: Path,
    *,
    conversion_date: dt.date | None = None,
    user: Any = None,
    dry_run: bool = False,
    accept_suggestions: bool = False,
) -> dict[str, Any]:
    seconds: dict[str, float] = {}
    clock = time.perf_counter()

    def lap(stage: str) -> None:
        nonlocal clock
        now = time.perf_counter()
        seconds[stage] = round(now - clock, 3)
        clock = now

    with org_context(organisation):
        with transaction.atomic():
            batch = batch_for(organisation, conversion_date, user)
        summary: dict[str, Any] = {"batch": str(batch.public_id), "files": [], "seconds": seconds}
        summary["files"] = load_files(batch, directory, user)
        lap("upload_and_parse")
        parsed = sum(f.get("parse_seconds", 0.0) for f in summary["files"])
        rows = sum(sum(f["rows"].values()) for f in summary["files"] if f["rows"])
        seconds["parse"] = round(parsed, 3)
        summary["parser_rows_per_second"] = round(rows / parsed) if parsed else None
        build_decisions(batch)
        if accept_suggestions:
            for decision in MappingDecision.objects.filter(batch=batch, decision=Decision.PENDING):
                decide(decision, Decision.ACCEPTED, user=user)
        lap("decisions")
        report = run_dry_run(batch, user=user)
        lap("dry_run")
        summary["dry_run"] = {"counts": report["counts"], "can_import": report["can_import"]}
        summary["rejects"] = [r for t in report["by_type"] for r in t["rejects"]][:50]
        if dry_run or not report["can_import"]:
            summary["imported"] = False
            return summary
        from .importer import run_import
        from .tieout import tieout

        batch.refresh_from_db()
        state = run_import(batch, user=user)
        lap("import")
        summary["imported"] = True
        summary["counts"] = state.get("counts", {})
        summary["difference"] = tieout(batch)["difference"]
        lap("tieout")
        return summary
