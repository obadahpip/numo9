"""D-08-T07 — the statement's pay link pays the contact's open invoices oldest due first (P-02
intent path, one payment for several invoices). Acceptance: allocation equals oldest-first.

Covers: three open invoices of one customer (due Jul 1, Jul 15, Aug 14) → the statement email
carries /pay/statement/<token> (only the hash stored; the same URL next time); the public page
lists them oldest due first with the total; a part payment of 1,500.00 through the P-02 intent →
``payment_intent.succeeded`` (delivered twice) posts ONE customer payment allocated 565.00 to the
oldest, 935.00 to the next and nothing to the last, AR down by exactly 1,500.00, receipt numbers
listing the invoices paid; an invoice revised between the intent and the confirmation → 409, the
intent cancelled, nothing charged; paid in full → "paid"; no URL when online payments are off,
when the contact's pay link is turned off, or when nothing is owed.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.core.cache import cache
from django.test import Client, override_settings

from numo9.contacts.models import ContactPerson
from numo9.contacts.statement_engine import build_statement
from numo9.contacts.statements import StatementKind, send_statement
from numo9.i18n.errors import CatalogueError
from numo9.notifications.models import EmailMessage
from numo9.payments.disconnect import disconnect
from numo9.payments.intents import RevisionChanged, check_before_confirm
from numo9.payments.models import OnlinePayment, StatementPayLink
from numo9.payments.preferences import set_pay_link
from numo9.payments.receipts import receipt_context
from numo9.payments.statement_links import (
    issue_statement_link,
    prepare_statement_intent,
    resolve_statement,
    statement_pay_url,
    statement_token,
)
from numo9.sales.models import CustomerPayment
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from tests.paylink_helpers import DAY, intent_event, invoice_books, revise_to
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway, gl_balance
from tests.sales_helpers import draft

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture(autouse=True)
def fake(s3: str) -> Iterator[None]:
    FakeConnectGateway.reset()
    cache.clear()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def books() -> dict[str, Any]:
    """Invoice 101 (1,130.00, due Jul 15) plus an older one (565.00, due Jul 1) and a newer one
    (226.00, due Aug 14) for the same customer."""
    made = invoice_books()
    owner = made["owner"]
    older = draft(made, [("5", "100.00", "sales.ON.standard")], date=DAY - dt.timedelta(days=14))
    newer = draft(made, [("2", "100.00", "sales.ON.standard")], date=DAY + dt.timedelta(days=15))
    with org_context(made["org"]):
        older.due_date = DAY + dt.timedelta(days=16)
        older.save(update_fields=["due_date"])
        newer.due_date = DAY + dt.timedelta(days=60)
        newer.save(update_fields=["due_date"])
        ContactPerson.objects.create(
            organisation=made["org"],
            contact=made["customer"],
            first_name="Luc",
            email="ap@birchlane.ca",
            include_in_emails=True,
            is_primary=True,
        )
    made["older"], made["newer"] = approve(older, owner), approve(newer, owner)
    return made


def statement_email(books: dict[str, Any]) -> EmailMessage:
    with org_context(books["org"]):
        document = build_statement(books["customer"], StatementKind.OUTSTANDING, DAY)
        send_statement(books["customer"], document)
        found: EmailMessage | None = (
            EmailMessage.objects.filter(kind="contacts.statement").order_by("-id").first()
        )
    assert found is not None
    return found


def ar(books: dict[str, Any]) -> Decimal:
    from numo9.sales.receipts import ar_account

    with org_context(books["org"]):
        return D(gl_balance(books["org"], ar_account()))


def test_part_payment_is_allocated_oldest_due_first(books: dict[str, Any]) -> None:
    org, older, invoice, newer = books["org"], books["older"], books["invoice"], books["newer"]
    email = statement_email(books)
    url = next(w for w in email.text_body.split() if "/pay/statement/" in w)
    token = url.rsplit("/", 1)[1]
    with org_context(org):
        link = StatementPayLink.objects.get()
    assert statement_token(link) == token and token not in link.token_hash
    assert "Pays your open invoices, oldest first." in email.html_body
    assert statement_email(books).text_body.count(url) == 1  # the same URL next time
    # the public page: oldest due first, total
    page = Client().get(f"/api/v1/public/statement-pay/{token}").json()
    assert page["kind"] == "statement" and page["state"] == "payable"
    assert [line["amount"] for line in page["invoice"]["lines"]] == ["565.00", "1130.00", "226.00"]
    assert page["invoice"]["balance"] == "1921.00" and page["payment"]["available"] is True
    before = ar(books)
    payment, secret = prepare_statement_intent(resolve_statement(token), D("1500.00"))
    again, _secret = prepare_statement_intent(resolve_statement(token), D("1500.00"))
    assert again.pk == payment.pk and secret.endswith("_secret_x")
    assert payment.invoice_id == older.pk and payment.balance_snapshot == D("1921.00")
    check_before_confirm(payment)  # nothing changed
    assert intent_event(books, payment, "succeeded") == "processed"
    assert intent_event(books, payment, "succeeded") == "processed"  # re-sent: nothing more
    with org_context(org):
        payment.refresh_from_db()
        assert CustomerPayment.objects.filter(reference__startswith="Stripe").count() == 1
        allocations = {
            row.invoice_id: row.amount
            for row in payment.d05_payment.allocations.filter(deleted_at__isnull=True)  # type: ignore[union-attr]
        }
        for row in (older, invoice, newer):
            row.refresh_from_db()
    assert allocations == {older.pk: D("565.00"), invoice.pk: D("935.00")}
    assert (older.status, invoice.status, newer.status) == ("paid", "partially_paid", "approved")
    assert before - ar(books) == D("1500.00")
    with org_context(org):
        receipt = receipt_context(payment)
    assert receipt["invoice_number"].count(",") == 1 and receipt["remaining"] == D("421.00")
    assert resolve_statement(token).balance == D("421.00")


def test_changed_invoice_before_confirm_cancels_the_intent(books: dict[str, Any]) -> None:
    link = issue_statement_link(books["customer"], "CAD")
    token = statement_token(link) or ""
    payment, _secret = prepare_statement_intent(resolve_statement(token))
    assert payment.amount == D("1921.00")
    revise_to(books)  # 101 → 101-1 at 1,017.00
    with pytest.raises(RevisionChanged):
        check_before_confirm(payment)
    with org_context(books["org"]):
        payment.refresh_from_db()
    assert payment.status == "canceled"
    assert any(name == "cancel_payment_intent" for name, _p in FakeConnectGateway.calls)
    fresh, _s = prepare_statement_intent(resolve_statement(token))
    assert fresh.pk != payment.pk and fresh.amount == D("1808.00")
    with pytest.raises(CatalogueError):
        prepare_statement_intent(resolve_statement(token), D("1808.01"))


def test_paid_in_full_then_nothing_to_pay(books: dict[str, Any]) -> None:
    link = issue_statement_link(books["customer"], "CAD")
    token = statement_token(link) or ""
    payment, _secret = prepare_statement_intent(resolve_statement(token))
    intent_event(books, payment, "succeeded")
    state = resolve_statement(token)
    assert state.state == "paid" and state.balance == D("0.00")
    with org_context(books["org"]):
        assert OnlinePayment.objects.get().status == "succeeded"
        document = build_statement(books["customer"], StatementKind.OUTSTANDING, DAY)
    assert statement_pay_url(books["customer"], document) == ""


def test_no_url_when_turned_off_or_gateway_off(books: dict[str, Any]) -> None:
    customer = books["customer"]
    with org_context(books["org"]):
        document = build_statement(customer, StatementKind.OUTSTANDING, DAY)
    assert "/pay/statement/" in statement_pay_url(customer, document)
    set_pay_link(books["org"], False, contact=customer)
    assert statement_pay_url(customer, document) == ""
    set_pay_link(books["org"], None, contact=customer)
    disconnect(books["gateway"], books["owner"])
    assert statement_pay_url(customer, document) == ""
    email = statement_email(books)
    assert "Pay online" not in email.html_body
