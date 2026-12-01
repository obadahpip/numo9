"""R-02-T09 — "always show currency code" document option and the PDF template.

Acceptance (snapshot): a USD invoice's PDF shows "USD 1,000.00" — every amount of a document in
another currency than the base prints with its code ("$" alone reads as Canadian dollars); with
the option on, a CAD invoice prints "CAD 113.00". The text of the USD invoice matches the stored
snapshot (``tests/snapshots/invoice_pdf_usd.txt``, compared without whitespace). The formatter
writes "USD 1,234.56" in English and "1 234,56 USD" in French; the option is read and changed
through ``PATCH currencies``.
"""

from __future__ import annotations

import io
import os
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

import pypdf
import pytest
from django.test import Client

from numo9.documents.formatting import format_money, money_code, money_style
from numo9.orgsettings.service import get_settings
from numo9.sales.pdf import render_invoice_pdf
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from tests.fx_helpers import DAY, fx_books, rate
from tests.sales_helpers import draft

pytestmark = pytest.mark.django_db
SNAPSHOT = Path(__file__).parent / "snapshots" / "invoice_pdf_usd.txt"


def text_of(pdf: bytes) -> str:
    reader = pypdf.PdfReader(io.BytesIO(pdf))
    text = "\n".join(page.extract_text() for page in reader.pages)
    return "\n".join(
        line.rstrip()
        for line in re.sub(r"[ \t]+", " ", text.replace("\xa0", " ")).splitlines()
        if line.strip()
    )


def squeezed(text: str) -> str:
    return re.sub(r"\s+", "", text)


@pytest.fixture
def books() -> dict[str, Any]:
    books = fx_books()
    rate(DAY, "1.3684")
    with org_context(books["org"]):
        settings = get_settings(books["org"])
        settings.legal_name = "Maple Exports Inc."
        settings.save()
    return books


@pytest.mark.parametrize(
    ("amount", "locale", "code", "expected"),
    [
        ("1000", "en-ca", "USD", "USD\xa01,000.00"),
        ("-1234.5", "en-ca", "USD", "-USD\xa01,234.50"),
        ("1234.56", "fr-ca", "USD", "1\xa0234,56\xa0USD"),
        ("1234.56", "en-ca", "", "$1,234.56"),
    ],
)
def test_format_money_with_a_code(amount: str, locale: str, code: str, expected: str) -> None:
    assert format_money(Decimal(amount), locale, code) == expected
    with money_style(code):
        assert format_money(Decimal(amount), locale) == expected


def test_money_code_rule() -> None:
    assert money_code("USD", base="CAD") == "USD"
    assert money_code("CAD", base="CAD") == ""
    assert money_code("CAD", base="CAD", always=True) == "CAD"


def test_usd_invoice_pdf_shows_usd_amounts(books: dict[str, Any]) -> None:
    invoice = approve(
        draft(books, [("1", "1000.00", "sales.ON.standard")], currency="USD"), books["owner"]
    )
    text = text_of(render_invoice_pdf(invoice))
    assert "USD 1,000.00" in text
    assert "USD 1,130.00" in text
    assert "$1,130.00" not in text.replace("USD 1,130.00", "")
    if os.environ.get("NUMO9_UPDATE_SNAPSHOTS") or not SNAPSHOT.exists():
        SNAPSHOT.write_text(text + "\n", encoding="utf-8")
    assert squeezed(text) == squeezed(SNAPSHOT.read_text(encoding="utf-8"))


def test_option_prints_the_code_on_base_currency_documents(books: dict[str, Any]) -> None:
    invoice = approve(
        draft(books, [("1", "100.00", "sales.ON.standard")], currency="CAD"), books["owner"]
    )
    assert "$113.00" in text_of(render_invoice_pdf(invoice))
    client = Client()
    client.force_login(books["owner"])
    url = f"/api/v1/o/{books['org'].public_id}/currencies"
    assert client.get(url).json()["show_currency_code"] is False
    changed = client.patch(url, {"show_currency_code": True}, content_type="application/json")
    assert changed.status_code == 200, changed.content
    assert changed.json()["show_currency_code"] is True
    text = text_of(render_invoice_pdf(invoice))
    assert "CAD 113.00" in text and "$113.00" not in text
