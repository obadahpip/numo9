"""X-02-T27 — French invoice PDF: headings, terms, tax per component TPS / TVQ with the
registration numbers, payment instructions and the pay-link label, amounts in fr-CA.

Acceptance: the French invoice's text matches the approved French fixture
(tests/snapshots/invoice_pdf_fr-CA.txt — draft wording until the client's reviewer signs it
off, X-02-T48). Amounts are identical to the English rendition (only labels change).
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import pytest

from numo9.contacts.models import Contact
from numo9.documents.issued import regenerate, rendition
from numo9.i18n.documents import DocumentLocales
from numo9.sales.pdf import render_invoice_pdf
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from tests.sales_helpers import draft
from tests.test_invoice_pdf import normalised, squeezed, text_of

pytestmark = pytest.mark.django_db
SNAPSHOT = Path(__file__).parent / "snapshots" / "invoice_pdf_fr-CA.txt"


@pytest.fixture
def books() -> dict[str, Any]:
    """The invoice PDF books (tests/test_invoice_pdf.py): GST/HST and QST registrations."""
    import datetime as dt

    from numo9.orgsettings.models import TaxRegistration
    from numo9.orgsettings.service import get_settings
    from tests.journal_helpers import people
    from tests.sales_helpers import sales_books

    data = sales_books()
    org = data["org"]
    with org_context(org):
        settings = get_settings(org)
        settings.legal_name = "Refined Interiors Inc."
        settings.mailing_line1 = "200 King Street West, Suite 1200"
        settings.mailing_city, settings.mailing_province = "Toronto", "ON"
        settings.mailing_postal_code = "M5V 2T6"
        settings.save()
        for kind, number in (("rt", "123456782RT0001"), ("qst", "1234567890TQ0001")):
            TaxRegistration(
                organisation=org, type=kind, number=number, effective_from=dt.date(2020, 1, 1)
            ).save()
    data["owner"] = people(org)["owner"]
    return data


def _quebec_invoice(books: dict[str, Any]) -> Any:
    invoice = draft(
        books,
        [("3", "250.00", "sales.QC.standard"), ("1", "120.00", "sales.QC.standard")],
        province="QC",
        notes="Merci de votre confiance.",
    )
    return approve(invoice, books["owner"])


@pytest.mark.gap("gap-42")
def test_french_invoice_matches_the_approved_fixture(books: dict[str, Any]) -> None:
    invoice = _quebec_invoice(books)  # Quebec customer, no choice → French (Bill 96 rule)
    with org_context(books["org"]):
        assert rendition("invoice", invoice.public_id).language == "fr-ca"  # type: ignore[union-attr]
    pdf = render_invoice_pdf(invoice, pay_link="https://pay.numo9.ca/p/abc123")
    text = normalised(text_of(pdf))
    for expected in (
        "Facture",
        "Numéro de facture INV-0001",
        "Date de facturation",
        "Facturer à",
        "Numéro d’inscription à la TPS/TVH : 123456782 RT 0001",
        "Numéro d’inscription à la TVQ : 1234567890 TQ 0001",
        "Sous-total",
        "Montant dû",
        "Comment payer",
        "Payer en ligne : https://pay.numo9.ca/p/abc123",
        "Avis de paiement — à détacher et à retourner avec votre paiement",
        "Montant joint",
    ):
        assert expected in text.replace("\xa0", " "), expected
    flat = text.replace("\xa0", " ")
    # Tax per component with the French names: TPS 5 % and TVQ 9,975 % of 870,00 $.
    assert re.search(r"TPS.*43,50 \$", flat) and re.search(r"TVQ.*86,78 \$", flat)
    assert "1 000,28 $" in flat  # 870,00 + 43,50 + 86,78
    for english in ("Invoice number", "Amount due", "Bill to", "Payment advice"):
        assert english not in text
    if os.environ.get("NUMO9_UPDATE_SNAPSHOTS") or not SNAPSHOT.exists():
        SNAPSHOT.write_text(text + "\n", encoding="utf-8")
    assert squeezed(text) == squeezed(SNAPSHOT.read_text(encoding="utf-8"))


def test_amounts_are_identical_in_both_languages(books: dict[str, Any]) -> None:
    invoice = _quebec_invoice(books)
    french = text_of(render_invoice_pdf(invoice))
    english = text_of(
        render_invoice_pdf(invoice, locales=DocumentLocales("en-ca", None, "contact"))
    )
    amounts_fr = [
        a.replace("\xa0", "") for a in re.findall(r"(\d{1,3}(?:\xa0\d{3})*,\d{2})\xa0\$", french)
    ]
    amounts_en = [
        a.replace(",", "").replace(".", ",")
        for a in re.findall(r"\$(\d{1,3}(?:,\d{3})*\.\d{2})", english)
    ]
    assert amounts_fr and sorted(amounts_fr) == sorted(amounts_en)


def test_payment_terms_print_in_the_document_language(books: dict[str, Any]) -> None:
    from numo9.contacts.models import PaymentTerm

    with org_context(books["org"]):
        term = (
            PaymentTerm.objects.filter(code__icontains="30").first() or PaymentTerm.objects.first()
        )
        assert term is not None
        term.name_i18n = {"en-ca": "Net 30", "fr-ca": "Net 30 jours"}
        term.save()
    invoice = draft(books, [("1", "100.00", "sales.QC.standard")], province="QC", terms=term)
    approved = approve(invoice, books["owner"])
    assert "Net 30 jours" in text_of(render_invoice_pdf(approved))
    with org_context(books["org"]):
        english = regenerate("invoice", approved, "en-ca")
        Contact.objects.filter(pk=approved.contact_id).update(document_language="en-ca")
    assert english.rendition == 2
