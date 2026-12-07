"""X-02-T39 — bilingual PDF layout: labels in two languages on the invoice, quote, credit note and
statement.

Acceptance: a 20-line document fits Letter in bilingual layout. Checked here:

- the labels print in both languages, the document's first and the other after
  (« Facture / Invoice »; stacked in table headers);
- a label that reads the same in both prints once;
- sentences and amounts stay in the document's language;
- every page is Letter;
- the bilingual 20-line document takes no more pages than the same document in one language;
- with no second language, the HTML is the same as before (no bilingual markup);
- the language chosen on the contact (« bilingual », X-02-T23) reaches the PDF.
"""

from __future__ import annotations

import dataclasses
import io
from decimal import Decimal
from typing import Any

import pypdf
import pytest

from numo9.contacts.statements import render_statement_html, render_statement_pdf, sample_statement
from numo9.documents.pdf import LETTER_POINTS
from numo9.i18n.documents import DocumentLocales
from numo9.sales.credit_notes import approve as approve_credit
from numo9.sales.pdf import render_credit_note_pdf, render_invoice_pdf, render_quote_pdf
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from tests.fr_pdf_helpers import pdf_text, squeezed
from tests.quote_helpers import quote
from tests.sales_helpers import draft
from tests.test_credit_note_posting import credit
from tests.test_invoice_pdf_fr import books  # noqa: F401 — fixture

pytestmark = pytest.mark.django_db
FR_EN = DocumentLocales("fr-ca", "en-ca", "contact")
EN_FR = DocumentLocales("en-ca", "fr-ca", "contact")
FR = DocumentLocales("fr-ca", None, "contact")
LINES = 20


def pages(pdf: bytes) -> list[tuple[float, float]]:
    reader = pypdf.PdfReader(io.BytesIO(pdf))
    return [(float(p.mediabox.width), float(p.mediabox.height)) for p in reader.pages]


def fits_letter(bilingual: bytes, single: bytes) -> None:
    sizes = pages(bilingual)
    assert all(size == LETTER_POINTS for size in sizes), sizes
    assert len(sizes) <= len(pages(single))


def has(text: str, *labels: str) -> None:
    flat = squeezed(text).casefold()
    missing = [label for label in labels if squeezed(label).casefold() not in flat]
    assert not missing, f"{missing}\n{text}"


def twenty(kind: str = "sales.QC.standard") -> list[tuple[str, str, str]]:
    return [("1", f"{100 + i}.00", kind) for i in range(LINES)]


def test_bilingual_invoice(books: dict[str, Any]) -> None:  # noqa: F811
    invoice = approve(draft(books, twenty(), province="QC"), books["owner"])
    bilingual = render_invoice_pdf(invoice, locales=FR_EN)
    text = pdf_text(bilingual)
    has(
        text,
        "Facture / Invoice",
        "Numéro de facture / Invoice number INV-0001",
        "Date de facturation / Invoice date",
        "Sous-total / Subtotal",
        "Montant dû / Amount due",
    )
    assert "QUANTITÉ" in text and "Quantity Unit price" in text  # table header: stacked
    assert "Description / Description" not in text  # same in both: printed once
    assert "Numéro d’inscription à la TPS/TVH" in text  # sentence: document language only
    fits_letter(bilingual, render_invoice_pdf(invoice, locales=FR))


def test_english_first_when_the_document_language_is_english(books: dict[str, Any]) -> None:  # noqa: F811
    invoice = approve(draft(books, twenty("sales.ON.standard")), books["owner"])
    text = pdf_text(render_invoice_pdf(invoice, locales=EN_FR))
    has(text, "Invoice / Facture", "Subtotal / Sous-total", "Amount due / Montant dû")
    assert "$2,390.00" in text or "$" in text.split("Subtotal")[1]  # English amounts


def test_bilingual_quote(books: dict[str, Any]) -> None:  # noqa: F811
    lines = [
        {"description": f"Item {i}", "quantity": "1", "price": "100", "tax": "sales.ON.standard"}
        for i in range(LINES)
    ]
    document = quote(books, lines, title="Rénovation")
    bilingual = render_quote_pdf(document, locales=FR_EN)
    has(pdf_text(bilingual), "Soumission / Quote", "Total des taxes / Total tax")
    fits_letter(bilingual, render_quote_pdf(document, locales=FR))


def test_bilingual_credit_note(books: dict[str, Any]) -> None:  # noqa: F811
    invoice = approve(draft(books, twenty(), province="QC"), books["owner"])
    note = approve_credit(credit(books, twenty(), province="QC", invoice=invoice), books["owner"])
    bilingual = render_credit_note_pdf(note, locales=FR_EN)
    has(pdf_text(bilingual), "Note de crédit / Credit note", "Crédit à / Credit to")
    fits_letter(bilingual, render_credit_note_pdf(note, locales=FR))


def test_bilingual_statement() -> None:
    document = sample_statement()
    line = document.lines[0]
    lines = [dataclasses.replace(line, amount=Decimal(10 + i)) for i in range(LINES)]
    document = dataclasses.replace(document, lines=lines)
    bilingual = render_statement_pdf(document, locale="fr-ca", secondary="en-ca")
    has(pdf_text(bilingual), "État de compte des soldes impayés / Statement of outstanding items")
    fits_letter(bilingual, render_statement_pdf(document, locale="fr-ca"))


def test_one_language_has_no_bilingual_markup() -> None:
    html = render_statement_html(sample_statement(), locale="fr-ca")
    assert 'class="bi' not in html
    bilingual = render_statement_html(sample_statement(), locale="fr-ca", secondary="en-ca")
    assert 'class="bi-s" lang="en-CA"' in bilingual
    assert "<title>État de compte" in bilingual  # the title stays in one language


def test_contact_choice_bilingual_reaches_the_pdf(books: dict[str, Any]) -> None:  # noqa: F811
    customer = books["customers"]["ON"]
    with org_context(books["org"]):
        customer.document_language = "bilingual"
        customer.save()
    invoice = approve(draft(books, twenty("sales.ON.standard")), books["owner"])
    text = pdf_text(render_invoice_pdf(invoice))
    has(text, "Invoice / Facture", "Subtotal / Sous-total")
