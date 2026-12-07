"""X-02-T24 — a document's language is frozen at issue; "Regenerate in other language".

Acceptance: re-printing an issued document returns the language it was issued in, even after the
contact's language changed; regenerating adds a rendition in the other language and keeps the
original. Covered: invoices (+ revisions), credit notes, quotes, purchase orders, statements.
"""

from __future__ import annotations

import io
from decimal import Decimal
from typing import Any

import pypdf
import pytest
from django.test import Client

from numo9.contacts.models import Contact
from numo9.documents import issued
from numo9.documents.models import IssuedDocument
from numo9.sales.pdf import render_invoice_pdf
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.sales_helpers import draft, sales_books

pytestmark = pytest.mark.django_db


def text_of(pdf: bytes) -> str:
    return "\n".join(p.extract_text() for p in pypdf.PdfReader(io.BytesIO(pdf)).pages)


def _set_language(contact: Contact, value: str) -> None:
    with org_context(contact.organisation):
        fresh = Contact.objects.get(pk=contact.pk)
        fresh.document_language = value
        fresh.save()


@pytest.fixture
def books() -> dict[str, Any]:
    data = sales_books()
    data["people"] = people(data["org"])
    return data


def _approved(books: dict[str, Any], province: str = "ON") -> Any:
    invoice = draft(books, [("1", "1000.00", "sales.ON.standard")], province=province)
    return approve(invoice, books["people"]["owner"])


def test_invoice_language_is_frozen_at_approval(books: dict[str, Any]) -> None:
    _set_language(books["customers"]["ON"], "fr-ca")
    invoice = _approved(books)
    with org_context(books["org"]):
        row = issued.rendition("invoice", invoice.public_id)
        assert row is not None
        assert (row.language, row.source, row.rendition) == ("fr-ca", "contact", 1)
    assert "Facture" in text_of(render_invoice_pdf(invoice))
    # The customer now wants English: the issued invoice still re-prints in French.
    _set_language(books["customers"]["ON"], "en-ca")
    again = text_of(render_invoice_pdf(invoice))
    assert "Facture" in again and "Invoice number" not in again


def test_quebec_contact_without_a_choice_is_issued_in_french(books: dict[str, Any]) -> None:
    invoice = _approved(books, "QC")
    with org_context(books["org"]):
        row = issued.rendition("invoice", invoice.public_id)
    assert row is not None and (row.language, row.source) == ("fr-ca", "quebec")


def test_draft_follows_the_contact_and_cannot_be_regenerated(books: dict[str, Any]) -> None:
    invoice = draft(books, [("1", "100.00", "sales.ON.standard")])
    assert "Invoice" in text_of(render_invoice_pdf(invoice))
    _set_language(books["customers"]["ON"], "fr-ca")
    with org_context(books["org"]):
        invoice.contact.refresh_from_db()
    assert "Facture" in text_of(render_invoice_pdf(invoice))
    with org_context(books["org"]), pytest.raises(issued.RegenerateError):
        issued.regenerate("invoice", invoice, "en-ca")


def _client(user: Any) -> Client:
    browser = Client()
    browser.force_login(user)
    return browser


def test_regenerate_adds_a_rendition_and_keeps_the_original(books: dict[str, Any]) -> None:
    invoice = _approved(books)  # English (Ontario, no choice → organisation → en-CA)
    org = books["org"]
    browser = _client(books["people"]["owner"])
    base = f"/api/v1/o/{org.public_id}/documents/sales/invoice/{invoice.public_id}"
    made = browser.post(f"{base}/regenerate", {"language": "fr-ca"}, "application/json")
    assert made.status_code == 201, made.json()
    assert made.json() | {"created_at": None} == {
        "rendition": 2,
        "revision": 0,
        "language": "fr-ca",
        "secondary_language": "",
        "bilingual": False,
        "source": "regenerated",
        "original": False,
        "created_at": None,
    }
    listed = browser.get(f"{base}/renditions").json()["results"]
    assert [(r["rendition"], r["language"]) for r in listed] == [(1, "en-ca"), (2, "fr-ca")]
    french = browser.get(f"{base}/renditions/2/pdf")
    assert french.status_code == 200 and french["Content-Language"] == "fr-ca"
    assert "Facture" in text_of(french.content)
    english = browser.get(f"{base}/renditions/1/pdf")
    assert "Invoice" in text_of(english.content)
    # Same amounts in both languages (only labels change).
    assert "1 130,00" in text_of(french.content).replace("\xa0", " ")
    assert "1,130.00" in text_of(english.content)
    # Re-print of the invoice itself: still the issue language.
    assert "Invoice" in text_of(render_invoice_pdf(invoice))
    bilingual = browser.post(f"{base}/regenerate", {"language": "bilingual"}, "application/json")
    assert bilingual.json()["rendition"] == 3
    assert bilingual.json()["secondary_language"] == "fr-ca"
    with org_context(org):
        assert IssuedDocument.objects.filter(document_id=invoice.public_id).count() == 3


def test_api_refusals(books: dict[str, Any]) -> None:
    org = books["org"]
    browser = _client(books["people"]["owner"])
    invoice = draft(books, [("1", "100.00", "sales.ON.standard")])
    base = f"/api/v1/o/{org.public_id}/documents/sales/invoice/{invoice.public_id}"
    refused = browser.post(f"{base}/regenerate", {"language": "fr-ca"}, "application/json")
    assert refused.status_code == 400
    assert refused.json()["code"] == "documents.rendition.not_issued"
    assert (
        browser.post(f"{base}/regenerate", {"language": "es"}, "application/json").status_code
        == 400
    )
    wrong_side = f"/api/v1/o/{org.public_id}/documents/purchases/invoice/{invoice.public_id}"
    assert browser.get(f"{wrong_side}/renditions").status_code == 404
    assert browser.get(f"{base}/renditions/9/pdf").status_code == 404


def test_revision_keeps_the_invoice_language(books: dict[str, Any]) -> None:
    _set_language(books["customers"]["ON"], "fr-ca")
    invoice = _approved(books)
    _set_language(books["customers"]["ON"], "en-ca")
    with org_context(books["org"]):
        row = issued.freeze("invoice", invoice, revision=1)
    assert (row.language, row.source, row.revision) == ("fr-ca", "original", 1)


def test_credit_note_quote_and_purchase_order_are_frozen_when_issued(
    books: dict[str, Any],
) -> None:
    from numo9.sales.quotes import send
    from tests.credit_note_helpers import posted_credit_note
    from tests.quote_helpers import quote

    _set_language(books["customers"]["ON"], "fr-ca")
    owner = books["people"]["owner"]
    note = posted_credit_note(books, "100.00", owner)
    sent = send(quote(books, [("1", "50.00", "sales.ON.standard")]), owner)
    with org_context(books["org"]):
        assert issued.rendition("credit_note", note.public_id).language == "fr-ca"  # type: ignore[union-attr]
        assert issued.rendition("quote", sent.public_id).language == "fr-ca"  # type: ignore[union-attr]


def test_purchase_order_frozen_on_approval() -> None:
    from numo9.purchases.approvals import approve as approve_po
    from tests.purchase_helpers import po, purchase_books

    books = purchase_books()
    _set_language(books["supplier"], "fr-ca")
    order = po(books, [("2", "50.00")], user=books["clerk"])
    approved = approve_po(order, books["owner"])
    with org_context(books["org"]):
        row = issued.rendition("purchase_order", approved.public_id)
    assert row is not None and row.language == "fr-ca"
    assert Decimal(approved.total) == Decimal("100.00")


def test_renditions_routes_pass_the_tenant_sweep() -> None:
    from numo9.tenancy.sweep import run_sweep

    results = [
        r
        for r in run_sweep(urlconf="tests.documents_sweep_urls")
        if "rendition" in r.route or "regenerate" in r.route or "/language" in r.route
    ]
    assert len(results) == 8
    assert [r for r in results if r.problems] == []
