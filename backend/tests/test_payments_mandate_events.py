"""P-04-T05 — setup_intent.succeeded, mandate.updated and payment_method.detached → mandate
status. Acceptance: a revoked mandate → automatic collection turned off + the organisation told.

Covers: setup_intent.succeeded (delivered twice) makes the setup-pending mandate active with
6789 / the bank name — once; setup_intent.requires_action (micro-deposits) → verification pending;
setup_intent.setup_failed → failed; mandate.updated "inactive" → revoked (revoked_by_customer), the
contact's auto-collect switched off, one notification to the owner, audited; an "active"
mandate.updated changes nothing; payment_method.detached of a card mandate → revoked (detached);
another active mandate keeps auto-collect on; events of an unknown setup intent are ignored.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from django.test import override_settings

from numo9.audit.models import AuditEvent
from numo9.notifications.models import Notification
from numo9.payments.mandates import send_setup_link, start_setup
from numo9.payments.models import PaymentMandate, PaymentPreference
from numo9.payments.preferences import set_auto_collect
from numo9.tenancy.context import org_context
from tests.mandate_helpers import deliver, mandate_books, set_up_mandate
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def pending(books: dict[str, Any], method: str = "acss_debit") -> PaymentMandate:
    mandate, _url = send_setup_link(books["customer"], email=False)
    start_setup(mandate, method)
    with org_context(books["org"]):
        mandate.refresh_from_db()
    return mandate


def auto_collect(books: dict[str, Any]) -> bool | None:
    with org_context(books["org"]):
        row = PaymentPreference.objects.filter(contact=books["customer"]).first()
    return row.auto_collect if row is not None else None


def test_setup_intent_events() -> None:
    books = mandate_books()
    mandate = pending(books)
    succeeded = FakeConnectGateway.complete_setup(mandate.setup_intent_id)
    assert deliver(books, "setup_intent.succeeded", succeeded, "evt_seti_ok_1") == "processed"
    assert deliver(books, "setup_intent.succeeded", succeeded, "evt_seti_ok_1") == "skipped"
    with org_context(books["org"]):
        mandate.refresh_from_db()
    assert (mandate.status, mandate.display_last4, mandate.bank_name) == (
        "active",
        "6789",
        "Td Canada Trust",
    )
    other = pending(books, "card")
    deliver(
        books,
        "setup_intent.requires_action",
        FakeConnectGateway.complete_setup(other.setup_intent_id, microdeposits=True),
    )
    with org_context(books["org"]):
        other.refresh_from_db()
    assert other.status == "verification_pending"
    third = pending(books)
    deliver(
        books,
        "setup_intent.setup_failed",
        {
            "id": third.setup_intent_id,
            "object": "setup_intent",
            "status": "requires_payment_method",
        },
    )
    with org_context(books["org"]):
        third.refresh_from_db()
    assert third.status == "failed"
    assert deliver(books, "setup_intent.succeeded", {"id": "seti_unknown"}) == "processed"


def test_revoked_mandate_turns_auto_collect_off_and_notifies() -> None:
    books = mandate_books()
    org = books["org"]
    mandate = set_up_mandate(books)
    set_auto_collect(org, True, contact=books["customer"])
    assert auto_collect(books) is True
    deliver(
        books,
        "mandate.updated",
        {"id": mandate.mandate_id, "object": "mandate", "status": "active"},
    )
    with org_context(org):
        mandate.refresh_from_db()
    assert mandate.status == "active"
    inactive = {
        "id": mandate.mandate_id,
        "object": "mandate",
        "status": "inactive",
        "payment_method": mandate.payment_method_id,
    }
    deliver(books, "mandate.updated", inactive, "evt_mandate_off_1")
    deliver(books, "mandate.updated", inactive, "evt_mandate_off_2")  # a second notice: no-op
    with org_context(org):
        mandate.refresh_from_db()
        told = Notification.objects.filter(
            title_key="notifications.payments.mandate_revoked"
        ).count()
        audited = AuditEvent.objects.filter(action="payments.mandate.revoked").count()
    assert (mandate.status, mandate.revoked_reason) == ("revoked", "revoked_by_customer")
    assert mandate.revoked_at is not None
    assert auto_collect(books) is False and told == 1 and audited == 1


def test_detached_card_with_another_active_mandate_keeps_auto_collect() -> None:
    books = mandate_books()
    set_up_mandate(books)
    card = set_up_mandate(books, "card")
    set_auto_collect(books["org"], True, contact=books["customer"])
    deliver(
        books, "payment_method.detached", {"id": card.payment_method_id, "object": "payment_method"}
    )
    with org_context(books["org"]):
        card.refresh_from_db()
    assert (card.status, card.revoked_reason) == ("revoked", "detached")
    assert auto_collect(books) is True  # the PAD mandate is still active
