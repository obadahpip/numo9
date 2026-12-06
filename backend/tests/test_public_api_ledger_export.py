"""W-01-T20 — full-ledger export (gap-48): an async A-08 job writes every posted journal line of a
book in a date range as JSON Lines or CSV; **the export ties to the trial balance** (Σ debit −
credit per account = the UI trial balance of the same date, in both books); the download URL is
signed and works for 24 hours (410 afterwards, file purged); a tampered token is refused."""

from __future__ import annotations

import csv
import io
import json
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.utils import timezone

from numo9.public_api import exports
from numo9.public_api.models import LedgerExport
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from tests.job_helpers import deliver
from tests.journal_helpers import people
from tests.public_api_helpers import bearer, issue_key
from tests.sales_helpers import draft, sales_books

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]

API = "/api/public/v1"


@pytest.fixture
def ctx(sent: list[dict[str, Any]]) -> dict[str, Any]:
    books = sales_books()
    who = people(books["org"])
    approve(draft(books, [("10", "100.00", "sales.ON.standard")]), who["owner"])
    approve(draft(books, [("3", "250.00", "sales.ON.standard")], province="BC"), who["owner"])
    _key, plain = issue_key(books["org"], ["accounting:read"])
    ui = Client()
    ui.force_login(who["owner"])
    return {**books, **who, "plain": plain, "ui": ui, "sent": sent}


def run_export(ctx: dict[str, Any], **body: Any) -> dict[str, Any]:
    started = Client().post(
        f"{API}/exports/ledger", body, content_type="application/json", headers=bearer(ctx["plain"])
    )
    assert started.status_code == 202, started.content
    assert started.json()["status"] == "queued" and started.json()["download_url"] is None
    message = next(m for m in ctx["sent"] if m["task"] == "numo9.public_api.ledger_export")
    ctx["sent"].clear()
    deliver(exports.ledger_export_job, message)
    shown = Client().get(started["Location"], headers=bearer(ctx["plain"]))
    assert shown.status_code == 200
    result: dict[str, Any] = shown.json()
    assert result["status"] == "ready" and result["download_url"], result
    return result


def download(url: str) -> Any:
    return Client().get(url)  # no credential: the signed token is the credential


@pytest.mark.parametrize("book", ["accounting", "tax"])
def test_gap_48_export_ties_to_the_ui_trial_balance(ctx: dict[str, Any], book: str) -> None:
    result = run_export(ctx, book=book, date_to="2026-12-31", format="jsonl")
    file = download(result["download_url"])
    assert file.status_code == 200 and file["Content-Type"] == "application/x-ndjson"
    records = [json.loads(line) for line in file.content.decode().splitlines()]
    assert len(records) == result["rows"] > 0
    assert result["total_debit"] == result["total_credit"]
    per_account: dict[str, Decimal] = defaultdict(Decimal)
    for record in records:
        per_account[record["account_code"]] += Decimal(record["debit"]) - Decimal(record["credit"])
    screen = (
        ctx["ui"]
        .get(
            f"/api/v1/o/{ctx['org'].public_id}/reports/trial_balance/run",
            {"as_of": "2026-12-31", "book": book},
        )
        .json()
    )
    tb: dict[str, Decimal] = {}
    for row in screen["rows"]:
        debit, credit = (Decimal(v or "0") for v in row["values"][:2])
        code = row["label"].split(" ")[0]
        tb[code] = debit - credit
    assert {k: v for k, v in per_account.items() if v} == {k: v for k, v in tb.items() if v}


def test_csv_dates_and_24_hour_expiry(ctx: dict[str, Any]) -> None:
    result = run_export(ctx, date_from="2027-01-01", date_to="2027-12-31", format="csv")
    assert result["rows"] == 0  # nothing posted in that range
    full = run_export(ctx, format="csv", date_to="2026-12-31")
    body = download(full["download_url"])
    rows = list(csv.DictReader(io.StringIO(body.content.decode())))
    assert len(rows) == full["rows"] and set(rows[0]) == set(exports.COLUMNS)
    tampered = download(full["download_url"][:-4] + "abcd")
    assert tampered.status_code == 410
    with org_context(ctx["org"]):
        LedgerExport.objects.filter(public_id=full["id"]).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
    assert download(full["download_url"]).status_code == 410
    shown = Client().get(f"{API}/exports/ledger/{full['id']}", headers=bearer(ctx["plain"]))
    assert shown.json()["download_url"] is None
    assert exports.purge_expired(ctx["org"]) == 1
    with org_context(ctx["org"]):
        purged = LedgerExport.objects.get(public_id=full["id"])
    assert (purged.status, purged.file_key) == ("expired", "")


def test_bad_range_is_400(ctx: dict[str, Any]) -> None:
    response = Client().post(
        f"{API}/exports/ledger",
        {"date_from": "2026-12-31", "date_to": "2026-01-01"},
        content_type="application/json",
        headers=bearer(ctx["plain"]),
    )
    assert response.status_code == 400 and "date_to" in response.json()["errors"]
