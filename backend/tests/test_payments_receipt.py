"""P-02-T10 — receipt PDF (Letter / inch, EN / FR keys) stored in the organisation's Documents and
emailed from the organisation's sender in the contact's language. Acceptance (gap-42): the
receipt email reaches the outbox with the FR template for a FR contact.

Covers: when the success commits, the receipt task issues R-2026-0001-style numbers once; the PDF
is a Letter page in French for a French-speaking customer ("Reçu", the amount "1 017,00", the
invoice 101-1) stored as a Document and attached to the invoice; the billing contact gets the
``payment_receipt`` email in French with the PDF attached, from the organisation (A-07 queue,
organisation sender); an English contact gets English; running the task again does nothing.
"""

from __future__ import annotations

import io
from collections.abc import Iterator
from typing import Any
from unittest import mock

import pypdf
import pytest
from django.test import override_settings
from django.utils import timezone

from numo9.contacts.models import ContactPerson
from numo9.files.attachments import attachments_of
from numo9.files.storage import open_object
from numo9.notifications.models import EmailMessage
from numo9.payments import tasks
from numo9.payments.intents import prepare_intent
from numo9.payments.paylinks import issue_link
from numo9.payments.receipts import issue_receipt
from numo9.payments.resolver import resolve
from numo9.tenancy.context import org_context
from tests.paylink_helpers import intent_event, invoice_books, revise_to
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def books_for(language: str) -> dict[str, Any]:
    made = invoice_books()
    revise_to(made)
    org = made["org"]
    with org_context(org):
        customer = made["customer"]
        customer.document_language = language
        customer.save()
        ContactPerson.objects.create(
            organisation=org,
            contact=customer,
            first_name="Luc",
            email="comptes@client.ca",
            include_in_emails=True,
            is_primary=True,
        )
    return made


def pay(books: dict[str, Any], capture: Any) -> Any:
    _link, token = issue_link(books["invoice"])
    payment, _s = prepare_intent(resolve(token))
    run = tasks.issue_receipt_task.run  # the receipt task, run here instead of by a worker
    with (
        mock.patch.object(tasks.issue_receipt_task, "delay", side_effect=run) as delay,
        capture(execute=True),
    ):
        intent_event(books, payment, "succeeded")
    delay.assert_called_once_with(payment.pk, books["org"].pk)
    with org_context(books["org"]):
        payment.refresh_from_db()
    return payment


@pytest.mark.gap("gap-42")
def test_a_french_contact_gets_a_french_receipt(
    s3: str, django_capture_on_commit_callbacks: Any
) -> None:
    books = books_for("fr-ca")
    payment = pay(books, django_capture_on_commit_callbacks)
    year = timezone.localdate().year
    assert payment.receipt_number == f"R-{year}-0001" and payment.receipt_sent_at is not None
    org = books["org"]
    with org_context(org):
        document = payment.receipt_document
        assert document is not None and document.name == f"receipt-R-{year}-0001.pdf"
        attached = attachments_of("sales.Invoice", books["invoice"].public_id)
        assert document.pk in {a.document_id for a in attached}
        handle = open_object(document.file_key)
        data = handle.read()
        handle.close()
        email = EmailMessage.objects.get(kind="payments.receipt")
    reader = pypdf.PdfReader(io.BytesIO(data))
    page = reader.pages[0]
    assert (round(float(page.mediabox.width)), round(float(page.mediabox.height))) == (612, 792)
    text = page.extract_text()
    assert (
        "Reçu de paiement" in text
        and "Reçu de" in text
        and "1\xa0017,00" in text
        and f"R-{year}-0001" in text
    )
    assert books["invoice"].current_revision.number_display in text
    assert email.to_email == "comptes@client.ca" and email.language == "fr-ca"
    assert email.subject.startswith("Reçu de votre paiement de la facture")
    assert email.organisation_id == org.pk
    assert email.attachments[0]["key"] == document.file_key
    # again: nothing new
    with org_context(org):
        issue_receipt(payment)
        assert EmailMessage.objects.filter(kind="payments.receipt").count() == 1


def test_an_english_contact_gets_english(s3: str, django_capture_on_commit_callbacks: Any) -> None:
    books = books_for("en-ca")
    pay(books, django_capture_on_commit_callbacks)
    with org_context(books["org"]):
        email = EmailMessage.objects.get(kind="payments.receipt")
    assert (
        email.subject.startswith("Receipt for your payment of invoice")
        and email.language == "en-ca"
    )
