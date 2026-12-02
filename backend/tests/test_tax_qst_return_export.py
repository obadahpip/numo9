"""G-04-T10 — the QST worksheet exports: PDF, CSV and XLSX carry the same lines, labels and
amounts as the screen (the API's ``lines``: export = screen); the PDF matches its stored
snapshot; French exports use Revenu Québec's labels; the GST/HST return exports to XLSX too."""

from __future__ import annotations

import csv
import io
import os
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.test import Client
from openpyxl import load_workbook

from numo9.tax import returns
from numo9.tax.return_export import render_csv, render_pdf, render_xlsx
from numo9.tenancy.context import org_context
from tests.qst_helpers import june_qst_books
from tests.test_report_exports import pdf_text, squeezed

pytestmark = pytest.mark.django_db
SNAPSHOT = Path(__file__).parent / "snapshots" / "qst_return_pdf.txt"


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = june_qst_books()
    with org_context(books["org"]):
        tax_return = returns.prepare(books["period"], books["owner"])
        tax_return = returns.recalculate(tax_return, books["owner"], entries={"210": "20.00"})
    client = Client()
    client.force_login(books["owner"])
    url = f"/api/v1/o/{books['org'].public_id}/tax/returns/{tax_return.public_id}"
    return {**books, "return": tax_return, "client": client, "url": url}


def _screen(ctx: dict[str, Any]) -> list[dict[str, Any]]:
    answer = ctx["client"].get(ctx["url"])
    assert answer.status_code == 200
    lines: list[dict[str, Any]] = answer.json()["lines"]
    return lines


def _xlsx_lines(body: bytes) -> tuple[list[list[Any]], list[list[Any]]]:
    sheet = load_workbook(io.BytesIO(body)).active
    values = [list(r) for r in sheet.iter_rows(values_only=True)]
    header = next(i for i, r in enumerate(values) if r[:3] == ["Line", "Description", "Amount"])
    return values[:header], values[header + 1 :]


def test_csv_equals_the_screen(ctx: dict[str, Any]) -> None:
    answer = ctx["client"].get(f"{ctx['url']}/csv")
    assert "qst-return-2026-06-01-2026-06-30-v1.csv" in answer["Content-Disposition"]
    rows = list(csv.reader(io.StringIO(answer.content.decode("utf-8-sig"))))
    assert rows[0] == ["Line", "Description", "Amount"]
    assert rows[1:] == [[r["line"], r["label"], r["amount"]] for r in _screen(ctx)]
    assert {r[0]: r[2] for r in rows[1:]}["215"] == "34.86"


def test_xlsx_equals_the_screen(ctx: dict[str, Any]) -> None:
    answer = ctx["client"].get(f"{ctx['url']}/xlsx")
    assert answer.status_code == 200
    assert answer["Content-Type"].startswith("application/vnd.openxmlformats")
    assert "qst-return-2026-06-01-2026-06-30-v1.xlsx" in answer["Content-Disposition"]
    heading, lines = _xlsx_lines(answer.content)
    assert lines == [[r["line"], r["label"], float(Decimal(r["amount"]))] for r in _screen(ctx)]
    assert heading[0][:2] == ["QST return", "Boulangerie Laval Inc."]
    assert ["QST number", "1234567890TQ0001"] in [h[:2] for h in heading]
    bold = load_workbook(io.BytesIO(answer.content)).active
    totals = {
        row[0].value
        for row in bold.iter_rows()
        if row[0].font.bold and row[0].value in {"205", "209", "215"}
    }
    assert totals == {"205", "209"}  # totals bold, the payment line not — as on the screen


def test_pdf_equals_the_screen_and_the_snapshot(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]):
        text = pdf_text(render_pdf(ctx["return"]))
    flat = squeezed(text)
    for row in _screen(ctx):
        amount = f"${Decimal(row['amount']):,.2f}"
        assert squeezed(f"{row['line']}{row['label']}{amount}") in flat, row
    for expected in ("QST return", "QST number: 1234567890TQ0001", "FPZ-500 (FPZ-500-V)"):
        assert squeezed(expected) in flat, expected
    if os.environ.get("NUMO9_UPDATE_SNAPSHOTS") or not SNAPSHOT.exists():
        SNAPSHOT.write_text(text + "\n", encoding="utf-8")
    assert flat == squeezed(SNAPSHOT.read_text(encoding="utf-8"))
    pdf = ctx["client"].get(f"{ctx['url']}/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


def test_french_exports_use_revenu_quebec_labels(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]):
        body = render_csv(ctx["return"], "fr-ca").decode("utf-8-sig")
        text = squeezed(pdf_text(render_pdf(ctx["return"], "fr-ca")))
        workbook = render_xlsx(ctx["return"], "fr-ca")
    labels = {r[0]: r[1] for r in list(csv.reader(io.StringIO(body)))[1:]}
    assert labels["203"] == "TVQ perçue ou à percevoir"
    assert labels["206"] == "Remboursements de la taxe sur les intrants (RTI)"
    assert labels["209"] == "Taxe nette (TVQ)"
    for expected in ("Déclaration de TVQ", "TVQ perçue ou à percevoir"):
        assert squeezed(expected) in text, expected
    sheet = load_workbook(io.BytesIO(workbook)).active
    assert sheet.title == "Déclaration de TVQ"


def test_the_gst_return_exports_to_xlsx_too() -> None:
    books = june_qst_books("Deux Exports Inc.")
    with org_context(books["org"]):
        tax_return = returns.prepare(books["gst_period"], books["owner"])
        body = render_xlsx(tax_return)
    heading, lines = _xlsx_lines(body)
    assert heading[0][0] == "GST/HST return"
    assert load_workbook(io.BytesIO(body)).active.title == "GST-HST return"
    assert {r[0]: r[2] for r in lines}["109"] == 66.5
