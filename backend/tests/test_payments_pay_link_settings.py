"""D-08-T06 — pay-link settings: organisation default, contact override, per-invoice toggle.
Acceptance: the toggle is respected in the email and the PDF.

Covers: with no setting the pay link is included (source "default"); the organisation turning it
off removes the Pay now block from the invoice email and the payment box from the PDF; a contact
set to "always" brings it back for that contact's invoices; an invoice switched off drops it
again, and null puts the invoice back on its contact's choice; the API answers {value, effective,
source, inherited} at each level, audits changes, refuses null for the organisation default, needs
payments.gateway.manage / contacts.contacts.manage / sales.invoices.send to change, 402 without
the Accounting product (writes); one row per level (database).
"""

from __future__ import annotations

import io
from collections.abc import Iterator
from typing import Any

import pdfplumber
import pytest
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.test import Client, override_settings

from numo9.audit.models import AuditEvent
from numo9.contacts.models import ContactPerson
from numo9.notifications.models import EmailMessage
from numo9.payments.models import PaymentPreference
from numo9.payments.preferences import include_pay_link, pay_link_setting, set_pay_link
from numo9.sales.email import send_invoice
from numo9.sales.pdf import render_invoice_pdf
from numo9.tenancy.context import org_context
from tests.entitlement_helpers import package, subscribe
from tests.paylink_helpers import invoice_books
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fake(s3: str) -> Iterator[None]:
    FakeConnectGateway.reset()
    cache.clear()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def books() -> dict[str, Any]:
    made = invoice_books()
    with org_context(made["org"]):
        ContactPerson.objects.create(
            organisation=made["org"],
            contact=made["customer"],
            first_name="Luc",
            email="ap@birchlane.ca",
            include_in_emails=True,
            is_primary=True,
        )
    return made


def channels(books: dict[str, Any]) -> tuple[bool, bool]:
    """(Pay now block in the email sent now, payment box in the PDF)."""
    org, invoice = books["org"], books["invoice"]
    with org_context(org):
        invoice.refresh_from_db()
        send_invoice(invoice, books["owner"])
        email = EmailMessage.objects.filter(kind="sales.invoice").order_by("-id").first()
        pdf = render_invoice_pdf(invoice)
    assert email is not None
    with pdfplumber.open(io.BytesIO(pdf)) as document:
        boxed = "Pay online" in document.pages[0].extract_text()
    return "Pay online" in email.html_body, boxed


def test_levels_are_respected_in_email_and_pdf(books: dict[str, Any]) -> None:
    org, invoice, customer = books["org"], books["invoice"], books["customer"]
    assert pay_link_setting(org, invoice=invoice) == {
        "value": None,
        "effective": True,
        "source": "default",
        "inherited": True,
    }
    assert channels(books) == (True, True)
    set_pay_link(org, False)
    assert not include_pay_link(invoice) and channels(books) == (False, False)
    set_pay_link(org, True, contact=customer)
    assert pay_link_setting(org, invoice=invoice)["source"] == "contact"
    assert channels(books) == (True, True)
    set_pay_link(org, False, invoice=invoice)
    assert pay_link_setting(org, invoice=invoice) == {
        "value": False,
        "effective": False,
        "source": "invoice",
        "inherited": True,
    }
    assert channels(books) == (False, False)
    set_pay_link(org, None, invoice=invoice)  # back to the contact's "always"
    assert include_pay_link(invoice) and channels(books) == (True, True)


def test_one_row_per_level(books: dict[str, Any]) -> None:
    org = books["org"]
    set_pay_link(org, False)
    set_pay_link(org, True)
    with org_context(org):
        assert PaymentPreference.objects.count() == 1
        with pytest.raises(IntegrityError), transaction.atomic():
            PaymentPreference.objects.create(organisation=org, include_pay_link=False)
        with pytest.raises(IntegrityError), transaction.atomic():
            PaymentPreference.objects.create(
                organisation=org, contact=books["customer"], invoice=books["invoice"]
            )


def test_api_levels_permissions_and_gate(books: dict[str, Any]) -> None:
    from numo9.accounts.models import User
    from numo9.entitlements.models import Subscription
    from numo9.tenancy.models import OrganisationMember

    org = books["org"]
    subscribe(org, package("essentials", ["accounting"]))
    client = Client()
    client.force_login(books["owner"])
    base = f"/api/v1/o/{org.public_id}"
    urls = {
        "org": f"{base}/payments/pay-link-setting",
        "contact": f"{base}/contacts/{books['customer'].public_id}/pay-link-setting",
        "invoice": f"{base}/invoices/{books['invoice'].public_id}/pay-link-setting",
    }
    assert client.get(urls["invoice"]).json() == {
        "value": None,
        "effective": True,
        "source": "default",
        "inherited": True,
    }

    def put(url: str, value: bool | None) -> Any:
        return client.put(url, {"include_pay_link": value}, content_type="application/json")

    assert put(urls["org"], None).status_code == 400
    assert put(urls["org"], False).json()["effective"] is False
    assert put(urls["contact"], True).json() == {
        "value": True,
        "effective": True,
        "source": "contact",
        "inherited": False,
    }
    assert put(urls["invoice"], False).json()["source"] == "invoice"
    assert put(urls["invoice"], None).json() == {
        "value": None,
        "effective": True,
        "source": "contact",
        "inherited": True,
    }
    with org_context(org):
        assert AuditEvent.objects.filter(action="payments.pay_link_setting").count() == 4
    clerk = User.objects.create_user("clerk@maple.ca", name="Clerk")
    OrganisationMember.objects.create(organisation=org, user=clerk, role="employee")
    other = Client()
    other.force_login(clerk)
    assert (
        other.put(
            urls["org"], {"include_pay_link": True}, content_type="application/json"
        ).status_code
        == 403
    )
    with org_context(org):
        current = Subscription.objects.get()
        current.package = package("payroll_only", ["payroll"])
        current.save()
    # changing a setting is a write of Accounting: refused once the package has none
    assert put(urls["invoice"], True).status_code == 402
