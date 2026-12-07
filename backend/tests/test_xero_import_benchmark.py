"""T-01-T56 — performance benchmark: a generated Xero dataset (``tests/xero_dataset.scaled``)
imported the way an operator runs it (``operator.import_directory``: upload, scan, parse,
decisions, dry run, import, tie-out), with the seconds of every stage and the parser's rows per
second printed.

Sizes come from the environment: ``XERO_BENCH_INVOICE_LINES`` (default 20) and
``XERO_BENCH_BANK_LINES`` (default 10) for the whole import, ``XERO_BENCH_PARSER_LINES``
(default 5,000 invoice lines, half as many bank lines) for the parser alone — the everyday suite
runs them small as a smoke test. The acceptance run (on staging) is 100,000 invoice lines and
50,000 bank lines with ``XERO_BENCH_ENFORCE=1``, which asserts the plan's budgets: the import
under 15 minutes and the parser at 5,000 rows/s or more. ``XERO_BENCH_OUT`` writes the import's
summary as JSON to that path.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import pytest

from numo9.tenancy.context import org_context
from numo9.xero_import.batches import start_batch
from numo9.xero_import.operator import import_directory, load_files
from tests.xero_dataset import scaled
from tests.xero_import_helpers import OWNERS, import_org

pytestmark = pytest.mark.django_db

INVOICE_LINES = int(os.environ.get("XERO_BENCH_INVOICE_LINES", "20"))
BANK_LINES = int(os.environ.get("XERO_BENCH_BANK_LINES", "10"))
PARSER_LINES = int(os.environ.get("XERO_BENCH_PARSER_LINES", "5000"))
ENFORCE = os.environ.get("XERO_BENCH_ENFORCE") == "1"
IMPORT_BUDGET_SECONDS = 15 * 60
PARSER_ROWS_PER_SECOND = 5_000


def test_import_benchmark(s3: str, clamd: Any, tmp_path: Path, settings: Any) -> None:
    settings.NUMO9_IMPORT_MAX_FILE_SIZE = 100 * 1024 * 1024
    data = scaled(INVOICE_LINES, BANK_LINES)
    for _folder, name, content in data.files():
        (tmp_path / name).write_bytes(content)
    org = import_org("Benchmark Outfitters Ltd")
    started = time.perf_counter()
    summary = import_directory(
        org,
        tmp_path,
        conversion_date=data.conversion,
        user=OWNERS[org.pk],
        accept_suggestions=True,
    )
    total = time.perf_counter() - started
    assert summary["imported"], summary["rejects"]
    assert summary["difference"] == "0.00"
    result = {
        "invoice_lines": INVOICE_LINES,
        "bank_lines": BANK_LINES,
        "rows": sum(sum(f["rows"].values()) for f in summary["files"] if f["rows"]),
        "seconds": {**summary["seconds"], "total": round(total, 3)},
        "parser_rows_per_second": summary["parser_rows_per_second"],
        "counts": summary["counts"],
    }
    print("\nT-01-T56 benchmark:", json.dumps(result, indent=2))
    if os.environ.get("XERO_BENCH_OUT"):
        Path(os.environ["XERO_BENCH_OUT"]).write_text(json.dumps(result, indent=2))
    if ENFORCE:
        assert total < IMPORT_BUDGET_SECONDS, result
        assert (summary["parser_rows_per_second"] or 0) >= PARSER_ROWS_PER_SECOND, result


def test_parser_benchmark(s3: str, clamd: Any, tmp_path: Path, settings: Any) -> None:
    """Upload and parse only (no loaders): the parser's rows per second on the largest files."""
    settings.NUMO9_IMPORT_MAX_FILE_SIZE = 100 * 1024 * 1024
    data = scaled(PARSER_LINES, PARSER_LINES // 2)
    for folder, name, content in data.files(month_end_tbs=False):
        if folder in ("sales_invoices", "account_transactions"):
            (tmp_path / name).write_bytes(content)
    org = import_org("Parser Benchmark Ltd")
    with org_context(org):
        batch = start_batch(org, data.conversion, user=OWNERS[org.pk])
        files = load_files(batch, tmp_path, OWNERS[org.pk])
    rows = sum(sum(f["rows"].values()) for f in files)
    seconds = sum(f["parse_seconds"] for f in files)
    assert all(f["rows"].get("rejected", 0) == 0 for f in files), files
    rate = rows / seconds
    print(f"\nT-01-T56 parser: {rows:,} rows in {seconds:.1f} s ({rate:,.0f} rows/s)")
    if ENFORCE:
        assert rate >= PARSER_ROWS_PER_SECOND, (rows, seconds)
