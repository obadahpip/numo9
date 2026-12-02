"""H-07-T16 — stock-take printable sheet PDF (WeasyPrint, Letter), snapshot-tested.

Acceptance (snapshot approved): every page is Letter (8.5 × 11 in) with the text inside the 1 in
margins; the sheet names the stock take, organisation and location, lists every line (item, batch
/ serial, unit) with a box for the count; a blind count prints no system quantity, a submitted one
does; the extracted text equals the stored snapshot (``NUMO9_UPDATE_SNAPSHOTS=1`` rewrites it
after review); the API answers the PDF inline; stock reports print no book or basis label."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client

from numo9.inventory import stocktake as service
from numo9.inventory.stocktake_pdf import render_sheet, sheet_context
from numo9.reports.engine import registry
from numo9.reports.header import header_for
from numo9.tenancy.context import org_context
from tests.test_report_statement_pdf import inside_margins, matches_snapshot, pdf_text, squeezed
from tests.tracking_helpers import batches, record, serials, tracking_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    books = tracking_books()
    record(books, "chair", "14", cost="5.00")
    record(books, "stain", "8", batches(("L-2311", "8")), cost="7.80")
    record(books, "saw", "1", serials("SN-042"), cost="120.00")
    return books


def started(books: dict[str, Any]) -> Any:
    take = service.create(books["org"], books["main"], books["owner"])
    return service.start(take, books["owner"])


def test_blind_sheet_is_letter_without_system_quantities(books: dict[str, Any]) -> None:
    take = started(books)
    pdf = render_sheet(take)
    text = pdf_text(pdf)
    for expected in (
        "Stock take ST-0001",
        "Maple & Pine Supply Co.",
        "Location: MAIN · Main",
        "Blind count: system quantities are not printed.",
        "CH-100 · Oak dining chair",
        "PT-500 · Wood stain 500 mL",
        "Batch L-2311",
        "SAW-9 · Mitre saw",
        "Serial SN-042",
        "Counted by",
        "Checked by",
    ):
        assert squeezed(expected) in squeezed(text), expected
    assert "System" not in text and "14" not in text.replace("ST-0001", "")
    inside_margins(pdf)
    stable = text.replace(dt.date.today().strftime("%-d %b %Y"), "<started>")
    matches_snapshot(stable, "stock_take_sheet_pdf.txt")


def test_submitted_sheet_prints_system_and_counted(books: dict[str, Any]) -> None:
    take = started(books)
    with org_context(books["org"]):
        lines = list(take.lines.order_by("position"))
    service.count(take, books["owner"], [(ln, "13" if ln.position == 0 else "1") for ln in lines])
    take = service.submit(take, books["owner"], zero_uncounted=True)
    context = sheet_context(take)
    assert context["show_system"] is True and not context["blind"]
    assert [(r["item"].split(" ")[0], r["system"], r["counted"]) for r in context["rows"]] == [
        ("CH-100", "14", "13"),
        ("PT-500", "8", "1"),
        ("SAW-9", "1", "1"),
    ]
    text = pdf_text(render_sheet(take))
    assert "SYSTEM" in text.upper() and "Submitted" in text


def test_api_serves_the_pdf_inline(books: dict[str, Any]) -> None:
    take = started(books)
    client = Client()
    client.force_login(books["owner"])
    response = client.get(
        f"/api/v1/o/{books['org'].public_id}/inventory/stock-takes/{take.public_id}/sheet"
    )
    assert response.status_code == 200 and response["Content-Type"] == "application/pdf"
    assert response["Content-Disposition"] == 'inline; filename="stock-take-ST-0001.pdf"'
    assert response.content.startswith(b"%PDF")


def test_stock_report_header_names_no_book_or_basis(books: dict[str, Any]) -> None:
    report = registry.get("inventory_valuation")
    header = header_for(books["org"], report, {"as_of": None}, today=dt.date(2026, 12, 2))
    assert (header.book_label, header.basis_label) == ("", "")
    assert header.period_label == "As at 2 Dec 2026"
