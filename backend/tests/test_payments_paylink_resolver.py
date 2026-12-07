"""P-02-T03 — link resolver: token → invoice chain → current revision; superseded → redirect
target; voided / paid → status. Acceptance: a link made for 101 resolves 101-1.

Covers: a fresh link is payable at 1,130.00; after the revision to 101-1 the same link resolves
101-1 at 1,017.00 with "superseded from 101" (and a URL naming revision 0 asks for a redirect,
naming the current one doesn't); a partial payment leaves the balance and the amount paid; paid in
full → paid; a voided invoice → void; revoked, expired and unknown tokens.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.test import override_settings
from django.utils import timezone

from numo9.payments.paylinks import issue_link, revoke_link
from numo9.payments.resolver import resolve
from numo9.sales.posting import approve, void
from numo9.sales.receipts import receive_payment
from tests.paylink_helpers import DAY, invoice_books, revise_to
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway
from tests.sales_helpers import draft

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


def test_a_101_link_resolves_101_1(books: dict[str, Any]) -> None:
    _link, token = issue_link(books["invoice"])
    before = resolve(token)
    assert before.payable and before.balance == D("1130.00") and before.superseded_from is None
    number = before.revision.number_display
    revise_to(books)
    after = resolve(token)
    assert after.payable and after.revision.number_display == f"{number}-1"
    assert after.balance == D("1017.00") and after.paid == D("0.00")
    assert after.superseded_from.number_display == number and after.redirect is False
    assert resolve(token, revision=0).redirect is True
    assert resolve(token, revision=1).redirect is False


def test_partial_paid_and_void(books: dict[str, Any]) -> None:
    _link, token = issue_link(books["invoice"])
    receive_payment(
        books["customer"],
        books["bank"],
        DAY,
        D("500.00"),
        books["owner"],
        allocations=[(books["invoice"], D("500.00"))],
    )
    partial = resolve(token)
    assert partial.payable and (partial.balance, partial.paid) == (D("630.00"), D("500.00"))
    receive_payment(
        books["customer"],
        books["bank"],
        DAY,
        D("630.00"),
        books["owner"],
        allocations=[(books["invoice"], D("630.00"))],
    )
    assert resolve(token).state == "paid"
    second = approve(draft(books, [("1", "50.00", "sales.ON.standard")]), books["owner"])
    _l, voided = issue_link(second)
    void(second, books["owner"], reason="Wrong customer")
    assert resolve(voided).state == "void"


def test_revoked_expired_unknown(books: dict[str, Any]) -> None:
    link, token = issue_link(books["invoice"])
    revoke_link(link)
    assert resolve(token).state == "revoked"
    _l, old = issue_link(books["invoice"], expires_at=timezone.now() - dt.timedelta(minutes=1))
    assert resolve(old).state == "expired"
    assert resolve("x" * 43).state == "not_found"
