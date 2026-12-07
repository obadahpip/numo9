"""X-02-T28 — French revision stamp and "superseded" watermark.

Acceptance: the PDF of 101-1 for a French customer shows « Révision 1 de la facture 101 —
remplace la version émise le … » with the date in fr-CA and the number unchanged; the
superseded version is watermarked « Remplacée »; tax names of a kept revision follow the
rendition's language.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.contacts.models import Contact
from numo9.i18n.documents import DocumentLocales
from numo9.sales.models import Invoice, InvoiceLine, InvoiceRevision
from numo9.sales.pdf import render_invoice_pdf, render_revision_pdf
from numo9.sales.posting import approve
from numo9.sales.revisions import pdf_snapshot
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.sales_helpers import draft, sales_books
from tests.test_invoice_revision_pdf import squeezed, text_of

pytestmark = pytest.mark.django_db
NBSP = " "


@pytest.fixture
def revised() -> dict[str, Any]:
    """INV-0001 for a French customer at 1 130,00 $ (issued 26 Oct 2026), revised to 1 017,00 $."""
    books = sales_books()
    org = books["org"]
    owner = people(org)["owner"]
    with org_context(org):
        Contact.objects.filter(pk=books["customers"]["ON"].pk).update(document_language="fr-ca")
    invoice = approve(draft(books, [("1", "1000.00", "sales.ON.standard")]), owner)
    with org_context(org):
        first = invoice.current_revision
        assert first is not None
        first.snapshot = pdf_snapshot(invoice, dt.date(2026, 10, 26))
        first.save()
        InvoiceLine._base_manager.filter(document=invoice).update(unit_price=Decimal("900.00"))
        invoice = Invoice.objects.get(pk=invoice.pk)
        second = InvoiceRevision(
            organisation=org,
            invoice=invoice,
            revision=1,
            snapshot=pdf_snapshot(invoice, dt.date(2026, 11, 3)),
            reason="Prix unitaire corrigé",
        )
        second.save()
        Invoice._base_manager.filter(pk=invoice.pk).update(current_revision=second)
        invoice = Invoice.objects.get(pk=invoice.pk)
    return {"invoice": invoice, "first": first, "second": second}


@pytest.mark.gap("gap-42")
def test_french_revision_stamp(revised: dict[str, Any]) -> None:
    text = text_of(render_invoice_pdf(revised["invoice"])).replace(NBSP, " ")
    assert "Numéro de facture INV-0001-1" in text  # the revision number is never localised
    assert squeezed(
        "Révision 1 de la facture INV-0001 — remplace la version émise le 26 oct. 2026"
    ) in squeezed(text)
    assert "1 017,00 $" in text and "Remplacée" not in text
    assert "TVH" in text and "HST" not in text


def test_french_superseded_watermark_and_names_of_the_kept_version(
    revised: dict[str, Any],
) -> None:
    text = text_of(render_revision_pdf(revised["first"])).replace(NBSP, " ")
    assert "Remplacée" in text
    assert "1 130,00 $" in text and "Révision" not in text
    assert "TVH" in text and "HST" not in text  # snapshot kept in English, printed in French
    english = text_of(
        render_revision_pdf(revised["first"], locales=DocumentLocales("en-ca", None, "contact"))
    )
    assert "Superseded" in english and "HST" in english
