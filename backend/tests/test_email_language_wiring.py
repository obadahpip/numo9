"""X-02-T41 — email language wiring.

Checked:

- every send path picks the email's language through ``email_locale``: the compose dialog's
  pick, else the contact's email language, else DocumentLocaleResolver (contact choice →
  Quebec rule → organisation → en-CA). Never the sender's interface language;
- the composer API shows the language, drafts in another one on request
  (``?language=fr-ca``) and sends in the picked one;
- the sent-email log stores the language: ``InvoiceEmail.language``, ``EmailMessage.language``
  and ``StatementSend.language``;
- the PDF keeps the invoice's own language when only the email language differs;
- quote emails show amounts and dates in the email's language.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.contacts.models import ContactPerson
from numo9.contacts.statements import sample_statement, send_statement
from numo9.documents.issued import rendition
from numo9.i18n.documents import email_locale
from numo9.notifications.models import EmailMessage
from numo9.sales.email import default_email, send_invoice
from numo9.sales.posting import approve
from numo9.sales.reminder_runs import _language
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.sales_helpers import draft, sales_books
from tests.test_invoice_email import captured  # noqa: F401 — fixture

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    books = sales_books("Maple Leaf Supply Ltd.")
    books["owner"] = people(books["org"])["owner"]
    org = books["org"]
    with org_context(org):
        for province, address in (("ON", "ap@on.ca"), ("QC", "comptes@qc.ca")):
            ContactPerson.objects.create(
                organisation=org,
                contact=books["customers"][province],
                first_name="Ana",
                email=address,
                include_in_emails=True,
                is_primary=True,
            )
    return books


def _invoice(books: dict[str, Any], province: str) -> Any:
    kind = f"sales.{province}.standard"
    return approve(draft(books, [("1", "100.00", kind)], province=province), books["owner"])


def _set(books: dict[str, Any], province: str, **fields: Any) -> Any:
    customer = books["customers"][province]
    with org_context(books["org"]):
        for name, value in fields.items():
            setattr(customer, name, value)
        customer.save()
    return customer


def test_resolution_order(books: dict[str, Any]) -> None:
    org = books["org"]
    quebec, ontario = books["customers"]["QC"], books["customers"]["ON"]
    with org_context(org):
        assert email_locale(quebec, org) == "fr-ca"  # Quebec rule (no choice)
        assert email_locale(ontario, org) == "en-ca"  # organisation / default
        assert email_locale(ontario, org, override="fr-CA") == "fr-ca"  # the dialog's pick
        assert email_locale(ontario, org, override="de") == "en-ca"  # unsupported: ignored
    _set(books, "QC", email_language="en-ca")
    with org_context(org):
        assert email_locale(quebec, org) == "en-ca"  # the contact's email language
    _set(books, "ON", document_language="bilingual", email_language="")
    with org_context(org):
        assert email_locale(ontario, org) == "en-ca"  # bilingual: the primary language


def test_quebec_contact_gets_a_french_email_and_the_log_says_so(
    books: dict[str, Any],
    s3: str,
    captured: list[Any],  # noqa: F811
) -> None:
    invoice = _invoice(books, "QC")
    with org_context(books["org"]):
        row = send_invoice(invoice, books["owner"])
        message = EmailMessage.platform_messages.get(public_id=row.email_messages[0])
    assert row.language == "fr-ca" and message.language == "fr-ca"
    assert row.subject == "Facture INV-0001 de Maple Leaf Supply Ltd."
    assert message.text_body.startswith("Bonjour,")


def test_email_language_differs_from_the_documents(
    books: dict[str, Any],
    s3: str,
    captured: list[Any],  # noqa: F811
) -> None:
    _set(books, "QC", document_language="fr-ca", email_language="en-ca")
    invoice = _invoice(books, "QC")
    with org_context(books["org"]):
        row = send_invoice(invoice, books["owner"])
        assert rendition("invoice", invoice.public_id).language == "fr-ca"  # type: ignore[union-attr]
    assert row.language == "en-ca" and row.subject.startswith("Invoice INV-0001")


def test_composer_shows_overrides_and_logs_the_language(
    books: dict[str, Any],
    s3: str,
    captured: list[Any],  # noqa: F811
) -> None:
    invoice = _invoice(books, "ON")
    client = Client()
    client.force_login(books["owner"])
    client.cookies["NEXT_LOCALE"] = "fr-CA"  # the sender works in French: no effect
    base = f"/api/v1/o/{books['org'].public_id}/invoices/{invoice.public_id}/email"
    first = client.get(base, HTTP_ACCEPT_LANGUAGE="fr-CA").json()
    assert (first["language"], first["language_default"]) == ("en-ca", "en-ca")
    assert first["languages"] == ["en-ca", "fr-ca"]
    assert first["subject"].startswith("Invoice INV-0001")
    french = client.get(f"{base}?language=fr-ca").json()
    assert (french["language"], french["language_default"]) == ("fr-ca", "en-ca")
    assert french["subject"].startswith("Facture INV-0001")
    assert french["message"].startswith("Bonjour,")
    sent = client.post(
        base,
        {
            "to": ["ap@on.ca"],
            "subject": french["subject"],
            "message": french["message"],
            "language": "fr-ca",
        },
        content_type="application/json",
    )
    assert sent.status_code == 201, sent.json()
    assert sent.json()["language"] == "fr-ca"
    with org_context(books["org"]):
        message = EmailMessage.platform_messages.filter(kind="sales.invoice").get()
    assert message.language == "fr-ca" and "Voir la facture" in message.text_body
    refused = client.post(
        base,
        {"to": ["ap@on.ca"], "subject": "x", "language": "de"},
        content_type="application/json",
    )
    assert refused.status_code == 400


def test_default_email_follows_the_contact_not_the_sender(books: dict[str, Any]) -> None:
    from django.utils import translation

    invoice = _invoice(books, "QC")
    with org_context(books["org"]), translation.override("en-ca"):
        assert default_email(invoice).language == "fr-ca"
        assert _language(invoice) == "fr-ca"  # payment reminders too


def test_statement_email_follows_the_resolver(
    books: dict[str, Any],
    s3: str,
    captured: list[Any],  # noqa: F811
) -> None:
    quebec = books["customers"]["QC"]
    with org_context(books["org"]):
        row = send_statement(quebec, sample_statement(), to=["comptes@qc.ca"])
    assert row.language == "fr-ca"
    assert row.subject.startswith("État de compte de")


def test_quote_email_amounts_in_the_email_language(
    books: dict[str, Any],
    s3: str,
    captured: list[Any],  # noqa: F811
) -> None:
    from numo9.sales.quote_email import send_quote
    from tests.quote_helpers import quote

    document = quote(
        books,
        [{"description": "Armoires", "quantity": "1", "price": "8000", "tax": "sales.QC.standard"}],
        province="QC",
    )
    with org_context(books["org"]):
        messages = send_quote(document, books["owner"], to=["comptes@qc.ca"])
        message = EmailMessage.platform_messages.get(pk=messages[0].pk)
    assert message.language == "fr-ca"
    assert "Total : 9 198,00 $ CAD" in message.text_body
