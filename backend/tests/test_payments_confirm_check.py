"""P-02-T06 — confirm-time re-validation. Acceptance: a revision during checkout → no charge.

The payer opens the page (intent for 101 at 1,130.00); the organisation revises the invoice to
101-1 before the payer presses Pay; the pre-confirm check finds another revision → the intent is
cancelled at Stripe (no charge possible), the row is ``canceled`` and 409
payments.pay.revision_changed is raised; a new intent is then made for 1,017.00. A balance change
without a revision (a payment recorded meanwhile) is refused the same way; nothing changed → the
check passes and the intent stays.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.test import override_settings

from numo9.payments.intents import RevisionChanged, check_before_confirm, prepare_intent
from numo9.payments.paylinks import issue_link
from numo9.payments.resolver import resolve
from numo9.sales.receipts import receive_payment
from tests.paylink_helpers import DAY, invoice_books, revise_to
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def books() -> dict[str, Any]:
    return invoice_books()


def test_a_revision_during_checkout_charges_nothing(books: dict[str, Any]) -> None:
    _link, token = issue_link(books["invoice"])
    payment, _secret = prepare_intent(resolve(token))
    assert check_before_confirm(payment).pk == payment.pk  # nothing changed: go ahead
    revise_to(books)
    with pytest.raises(RevisionChanged) as changed:
        check_before_confirm(payment)
    assert changed.value.status_code == 409
    assert changed.value.get_codes() == "payments.pay.revision_changed"
    payment.refresh_from_db()
    assert payment.status == "canceled"
    assert FakeConnectGateway.intents[payment.payment_intent_id]["status"] == "canceled"
    fresh, _s = prepare_intent(resolve(token))
    assert fresh.amount == D("1017.00") and fresh.pk != payment.pk


def test_a_balance_change_is_refused_too(books: dict[str, Any]) -> None:
    _link, token = issue_link(books["invoice"])
    payment, _secret = prepare_intent(resolve(token))
    receive_payment(
        books["customer"],
        books["bank"],
        DAY,
        D("130.00"),
        books["owner"],
        allocations=[(books["invoice"], D("130.00"))],
    )
    with pytest.raises(RevisionChanged):
        check_before_confirm(payment)
    fresh, _s = prepare_intent(resolve(token))
    assert fresh.amount == D("1000.00")
