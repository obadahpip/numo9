"""D-08-T09 — deliverable acceptance: the P-02 pay link is delivered on the invoice channels
(email, reminder, PDF with QR) and follows the current revision; paying through it posts like any
P-02 payment; a revoked link stays off every channel until a new one is issued.

One scenario: invoice 101 approved → its email's Pay now URL = the PDF QR = the reminder's
pay_url; revised to 101-1 → the next email, the new PDF and the OLD 101 PDF all carry the same URL,
which resolves 101-1 (superseded from 101); paying through it (intent + succeeded event) reduces
AR by exactly 1,017.00 and the paid invoice's next email has no block; on a second invoice the
chain link is revoked → no block, no PDF box, until ensure/“Issue a new link” makes a new one.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.core.cache import cache
from django.test import override_settings

from numo9.contacts.models import ContactPerson
from numo9.notifications.models import EmailMessage
from numo9.payments.chain import chain_link, ensure_chain_link, invoice_pay_url
from numo9.payments.intents import prepare_intent
from numo9.payments.paylinks import revoke_link
from numo9.payments.resolver import resolve
from numo9.sales.email import send_invoice
from numo9.sales.models import InvoiceRevision
from numo9.sales.pdf import pay_box_context, revision_context
from numo9.sales.posting import approve
from numo9.sales.receipts import ar_account
from numo9.sales.reminder_templates import reminder_context
from numo9.tenancy.context import org_context
from tests.paylink_helpers import intent_event, invoice_books, revise_to
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway, gl_balance
from tests.qr_decode import decode, matrix_from_svg, strip_quiet_zone
from tests.sales_helpers import draft

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture(autouse=True)
def fake(s3: str) -> Iterator[None]:
    FakeConnectGateway.reset()
    cache.clear()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def emailed_url(books: dict[str, Any], invoice: Any) -> str:
    with org_context(books["org"]):
        invoice.refresh_from_db()
        send_invoice(invoice, books["owner"])
        email = EmailMessage.objects.filter(kind="sales.invoice").order_by("-id").first()
    assert email is not None
    found = re.search(r"online: (\S+)", email.text_body)
    return found.group(1) if found else ""


def qr_of(context: dict[str, Any]) -> str:
    box = context["pay_box"]
    return decode(strip_quiet_zone(matrix_from_svg(str(box["qr"])))) if box else ""


def test_link_on_every_channel_follows_the_current_revision() -> None:
    books = invoice_books()
    org, invoice = books["org"], books["invoice"]
    with org_context(org):
        ContactPerson.objects.create(
            organisation=org,
            contact=books["customer"],
            first_name="Luc",
            email="ap@birchlane.ca",
            include_in_emails=True,
            is_primary=True,
        )
    url = emailed_url(books, invoice)
    assert "/pay/" in url
    with org_context(org):
        assert qr_of(pay_box_context(invoice)) == url
        reminder = reminder_context(
            invoice, 5, amount_due=D("1130.00"), link="https://v", language="en-ca"
        )
    assert reminder["pay_url"] == url
    revise_to(books)
    assert emailed_url(books, invoice) == url
    with org_context(org):
        first, current = InvoiceRevision.objects.filter(invoice=invoice).order_by("revision")
        assert qr_of(revision_context(first)) == url == qr_of(revision_context(current))
    state = resolve(url.rsplit("/", 1)[1])
    assert state.revision.pk == current.pk and state.superseded_from.pk == first.pk
    with org_context(org):
        before = D(gl_balance(org, ar_account()))
    payment, _secret = prepare_intent(state)
    intent_event(books, payment, "succeeded")
    with org_context(org):
        assert before - D(gl_balance(org, ar_account())) == D("1017.00")
    assert emailed_url(books, invoice) == ""  # paid: no Pay now block
    # a revoked chain link stays off every channel until a new one is issued
    second = approve(draft(books, [("1", "100.00", "sales.ON.standard")]), books["owner"])
    link = chain_link(second)
    assert link is not None and invoice_pay_url(second)
    revoke_link(link)
    assert invoice_pay_url(second) == ""
    with org_context(org):
        second.refresh_from_db()
        assert pay_box_context(second) == {"pay_box": None}
    fresh = ensure_chain_link(second)
    assert fresh is not None and fresh.pk != link.pk and invoice_pay_url(second)
