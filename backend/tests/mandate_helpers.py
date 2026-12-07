"""Helpers for the P-04 tests: books with PAD + cards on, a billing person, a mandate set up
through the public flow, and Connect events delivered through the processor."""

from __future__ import annotations

from typing import Any

from tests.payments_helpers import FakeConnectGateway


def mandate_books(language: str = "en-ca") -> dict[str, Any]:
    from numo9.contacts.models import ContactPerson
    from numo9.tenancy.context import org_context
    from tests.paylink_helpers import invoice_books

    made = invoice_books()
    gateway = made["gateway"]
    gateway.methods_enabled = ["card", "wallets", "acss_debit"]
    gateway.save()
    with org_context(made["org"]):
        customer = made["customer"]
        customer.language = language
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


def set_up_mandate(books: dict[str, Any], method: str = "acss_debit", **complete: Any) -> Any:
    """A mandate authorized through the public flow (setup link → SetupIntent → payer authorizes
    in the fake Stripe → status poll)."""
    from numo9.payments.mandates import refresh, send_setup_link, start_setup
    from numo9.tenancy.context import org_context

    mandate, _url = send_setup_link(books["customer"], books["owner"], email=False)
    start_setup(mandate, method)
    with org_context(books["org"]):
        mandate.refresh_from_db()
    FakeConnectGateway.complete_setup(mandate.setup_intent_id, card=method == "card", **complete)
    with org_context(books["org"]):
        mandate.refresh_from_db()
    return refresh(mandate)


def deliver(books: dict[str, Any], event_type: str, obj: dict[str, Any], event_id: str = "") -> str:
    """Store and process one Connect event; returns the processing outcome."""
    from numo9.payments.events import record_event
    from numo9.payments.processing import process_event
    from tests.payments_helpers import connect_event

    row, _created = record_event(
        connect_event(
            event_type, obj, account=books["gateway"].stripe_account_id, event_id=event_id
        )
    )
    return process_event(row.pk)
