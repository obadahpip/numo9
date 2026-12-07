"""T-01-T14 — parser job: rows written 2,000 at a time with status and messages; a job stopped
half-way resumes without duplicates; the same parse twice changes nothing, a new mapping starts
over; a 100k-row file parses with progress; the job notifies the person; the API starts it."""

from __future__ import annotations

import time
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from numo9.notifications.models import Notification
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.xero_import.models import ImportFile, ImportRow
from numo9.xero_import.parsing import parse_file
from numo9.xero_import.tasks import parse_job
from tests.journal_helpers import people
from tests.xero_import_helpers import fixture_bytes

pytestmark = pytest.mark.django_db
HEADER = "*Narration,*Date,Description,*AccountCode,*TaxRate,*Amount\r\n"


def journal_csv(rows: int) -> bytes:
    lines = [HEADER]
    for n in range(rows):
        day = (n % 28) + 1
        amount = "0.00" if n == 3 else ("bad" if n == 4 else f"{(n % 500) + 1}.25")
        lines.append(
            f"Journal {n // 2},{day:02d}-06-2026,Line {n},5515,Tax Exempt (0%),{amount}\r\n"
        )
    return "".join(lines).encode()


@pytest.fixture
def ctx(s3: str, clamd: Any) -> dict[str, Any]:
    org = Organisation.objects.create(name="Northbay Trail Outfitters")
    found = people(org)
    client = Client()
    client.force_login(found["owner"])
    base = f"/api/v1/o/{org.public_id}/imports/xero/batches"
    batch = client.post(base, {"conversion_date": "2026-07-01"}, content_type="application/json")
    return {
        "org": org,
        "client": client,
        "owner": found["owner"],
        "files": f"{base}/{batch.json()['id']}/files",
    }


def upload(ctx: dict[str, Any], name: str, data: bytes) -> ImportFile:
    answer = ctx["client"].post(ctx["files"], {"file": SimpleUploadedFile(name, data)})
    assert answer.status_code == 201, answer.content
    with org_context(ctx["org"]):
        file: ImportFile = ImportFile.objects.get(public_id=answer.json()["files"][0]["id"])
    return file


def rows_of(file: ImportFile) -> list[ImportRow]:
    return list(ImportRow.objects.filter(batch_id=file.batch_id, file=file).order_by("row_no"))


def test_rows_with_status_and_messages_and_api(ctx: dict[str, Any], sent: list[Any]) -> None:
    file = upload(ctx, "j.csv", fixture_bytes("manual_journals", "refined_manual_journals.csv"))
    answer = ctx["client"].post(f"{ctx['files']}/{file.public_id}/parse")
    assert answer.status_code == 202 and answer.json()["job"]
    message = next(m for m in sent if m["task"] == "numo9.xero_import.parse")
    parse_job.apply(kwargs=message["kwargs"], task_id=message["task_id"]).get()
    with org_context(ctx["org"]):
        file.refresh_from_db()
        assert file.status == "parsed" and file.row_stats["ok"] == 7
        first = rows_of(file)[0]
        assert first.row_no == 2 and first.raw["*Narration"] == "Ontario Corporation"
        assert first.parsed["date"] == "2026-06-03" and first.parsed["amount"] == "300.00"
        note = Notification.objects.get(recipient=ctx["owner"])
        assert note.title_key == "notifications.xero_import.parsed"
        assert (note.body_params["rows"], note.body_params["ok"]) == (7, 7)
    again = ctx["client"].post(f"{ctx['files']}/{file.public_id}/parse")
    assert again.json()["job"] == answer.json()["job"]  # same file, same mapping: one job


def test_restart_resumes_without_duplicates(ctx: dict[str, Any]) -> None:
    file = upload(ctx, "big.csv", journal_csv(5_000))
    seen: list[tuple[int, int]] = []

    def crash_after_first_chunk(done: int, total: int) -> None:
        seen.append((done, total))
        if len(seen) == 1:
            raise RuntimeError("worker lost")

    with org_context(ctx["org"]):
        with pytest.raises(RuntimeError):
            parse_file(file, progress=crash_after_first_chunk)
        assert len(rows_of(file)) == 2_000 and len(file.parsed_chunks) == 1
        stats = parse_file(file, progress=crash_after_first_chunk)
        rows = rows_of(file)
        assert len(rows) == 5_000 and len({r.row_no for r in rows}) == 5_000
        assert stats == {"ok": 4_998, "warning": 1, "rejected": 1, "skipped": 0}
        rejected = next(r for r in rows if r.status == "rejected")
        assert rejected.messages[0]["code"] == "xero_import.row.invalid_amount"
        assert seen[-1] == (5_000, 5_000)
        assert parse_file(file) == stats  # the same parse again: nothing changes
        assert len(rows_of(file)) == 5_000
        file.date_format = "mdy"  # a new decision: the rows are read again
        file.save()
        assert parse_file(file)["rejected"] > 1  # 13-06-2026… isn't month first


def test_100k_rows_parse_with_progress(ctx: dict[str, Any], settings: Any) -> None:
    settings.NUMO9_IMPORT_MAX_FILE_SIZE = 100 * 1024 * 1024
    file = upload(ctx, "huge.csv", journal_csv(100_000))
    updates: list[int] = []
    with org_context(ctx["org"]):
        started = time.perf_counter()
        stats = parse_file(file, progress=lambda done, total: updates.append(done))
        elapsed = time.perf_counter() - started
        assert sum(stats.values()) == 100_000 and len(updates) == 50
        assert updates[0] == 2_000 and updates[-1] == 100_000
    print(f"\n100k-row parse: {elapsed:.1f} s ({100_000 / elapsed:,.0f} rows/s)")
