"""D-08-T03 — invoice, reminder and statement emails include a "Pay now" block (EN / FR).
Acceptance: the queued email (Mailpit in staging) shows the button.

Covers: the invoice email of a connected organisation carries the button "Pay $1,130.00 CAD now"
linking to the invoice's chain pay link, the methods line and "always pays the current version",
and the plain-text part "Pay $1,130.00 CAD online: <URL>"; a French customer gets "Payer en
ligne" / "Payer 1 130,00 $ CAD maintenant"; the overdue reminder of the revised invoice carries
the same chain URL with the current balance; the statement email shows the block with the
statement's link ("oldest first") when a provider gives one; without active online payments
(disconnected) or once the invoice is paid, no block in any part.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.test import override_settings

from numo9.contacts import statements
from numo9.contacts.models import ContactPerson
from numo9.contacts.statements import StatementKind, sample_statement, send_statement
from numo9.notifications.models import EmailMessage
from numo9.payments.chain import chain_link, chain_url
from numo9.payments.disconnect import disconnect
from numo9.sales.email import send_invoice
from numo9.sales.receipts import receive_payment
from numo9.sales.reminder_channels import EmailReminderChannel, ReminderMessage
from numo9.sales.reminder_templates import reminder_context
from numo9.tenancy.context import org_context
from tests.paylink_helpers import DAY, invoice_books, revise_to
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture(autouse=True)
def fake(s3: str) -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def books_for(language: str = "en-ca") -> dict[str, Any]:
    made = invoice_books()
    with org_context(made["org"]):
        customer = made["customer"]
        customer.document_language = language  # X-02-T23 (was Contact.language)
        customer.save()
        ContactPerson.objects.create(
            organisation=made["org"],
            contact=customer,
            first_name="Luc",
            email="ap@birchlane.ca",
            include_in_emails=True,
            is_primary=True,
        )
    return made


def last_email(org: Any, kind: str) -> EmailMessage:
    with org_context(org):
        found: EmailMessage | None = EmailMessage.objects.filter(kind=kind).order_by("-id").first()
    assert found is not None
    return found


def url_of(books: dict[str, Any]) -> str:
    link = chain_link(books["invoice"])
    assert link is not None
    return chain_url(link)


def test_invoice_email_shows_the_pay_now_button() -> None:
    books = books_for()
    with org_context(books["org"]):
        send_invoice(books["invoice"], books["owner"])
    email = last_email(books["org"], "sales.invoice")
    url = url_of(books)
    assert f'href="{url}"' in email.html_body
    assert "Pay $1,130.00 CAD now" in email.html_body
    assert "Card, Apple Pay / Google Pay or pre-authorized debit." in email.html_body
    assert "Always pays the current version of the invoice." in email.html_body
    assert f"Pay $1,130.00 CAD online: {url}" in email.text_body
    # the "View invoice" button is still there
    assert "View invoice" in email.html_body


def test_french_customer_gets_the_french_block() -> None:
    books = books_for("fr-ca")
    with org_context(books["org"]):
        send_invoice(books["invoice"], books["owner"])
    email = last_email(books["org"], "sales.invoice")
    assert "Payer en ligne" in email.html_body
    nbsp = "\N{NO-BREAK SPACE}"
    html = email.html_body.replace("&nbsp;", nbsp).replace("&#160;", nbsp)
    assert f"Payer 1{nbsp}130,00{nbsp}$ CAD maintenant" in html
    assert "Règle toujours la version à jour de la facture." in email.html_body
    assert f"en ligne{nbsp}: {url_of(books)}" in email.text_body  # X-02 typography (no-break space)


def test_reminder_of_the_revised_invoice_carries_the_same_link() -> None:
    books = books_for()
    revise_to(books)
    invoice = books["invoice"]
    with org_context(books["org"]):
        context = reminder_context(
            invoice, 5, amount_due=D("1017.00"), link="https://app/v", language="en-ca"
        )
        EmailReminderChannel().send(
            ReminderMessage(invoice, invoice.contact, "invoice_reminder_overdue", "en-ca", context)
        )
    email = last_email(books["org"], "sales.invoice_reminder")
    url = url_of(books)
    assert f'href="{url}"' in email.html_body and "Pay $1,017.00 CAD now" in email.html_body
    assert f"Pay $1,017.00 CAD online: {url}" in email.text_body


def test_statement_email_shows_the_statement_link(monkeypatch: pytest.MonkeyPatch) -> None:
    books = books_for()
    statement_url = "https://app.numo9.ca/pay/statement/abcdefghijklmnopqrstuvwxyz0123456789ABCDEFG"
    monkeypatch.setattr(statements, "STATEMENT_PAY_URLS", [lambda contact, doc: statement_url])
    with org_context(books["org"]):
        send_statement(books["customer"], sample_statement(StatementKind.OUTSTANDING))
    email = last_email(books["org"], "contacts.statement")
    assert f'href="{statement_url}"' in email.html_body
    assert "Pays your open invoices, oldest first." in email.html_body
    assert f"online: {statement_url}" in email.text_body
    # no provider → no block
    monkeypatch.setattr(statements, "STATEMENT_PAY_URLS", [])
    with org_context(books["org"]):
        send_statement(books["customer"], sample_statement(StatementKind.OUTSTANDING))
    plain = last_email(books["org"], "contacts.statement")
    assert "Pay online" not in plain.html_body and "online:" not in plain.text_body


def test_no_block_without_online_payments_or_when_paid() -> None:
    books = books_for()
    disconnect(books["gateway"], books["owner"])
    with org_context(books["org"]):
        send_invoice(books["invoice"], books["owner"])
    email = last_email(books["org"], "sales.invoice")
    assert "Pay online" not in email.html_body and "online:" not in email.text_body


def test_no_block_once_paid() -> None:
    books = books_for()
    with org_context(books["org"]):
        receive_payment(
            books["customer"],
            books["bank"],
            DAY,
            D("1130.00"),
            None,
            allocations=[(books["invoice"], D("1130.00"))],
        )
        books["invoice"].refresh_from_db()
        send_invoice(books["invoice"], books["owner"])
    email = last_email(books["org"], "sales.invoice")
    assert "Pay online" not in email.html_body and "online:" not in email.text_body
