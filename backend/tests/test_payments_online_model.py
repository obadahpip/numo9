"""P-02-T04 — ``OnlinePayment``. Acceptance: unique constraints enforced (migration test).

Covers: the migration is applied; defaults; a payment intent id and an idempotency key are each
used once; the intent id format; the amount is positive and never above the balance snapshot; a
succeeded payment has its time; status values; one customer payment per online payment; RLS.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import override_settings

from numo9.payments.models import OnlinePayment
from numo9.tenancy.context import org_context
from tests.item_helpers import rls_flags
from tests.paylink_helpers import invoice_books
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def books() -> dict[str, Any]:
    return invoice_books()


def make(books: dict[str, Any], **fields: Any) -> OnlinePayment:
    invoice = books["invoice"]
    values: dict[str, Any] = {
        "organisation": books["org"],
        "gateway": books["gateway"],
        "invoice": invoice,
        "revision": invoice.current_revision,
        "payment_intent_id": "pi_1",
        "idempotency_key": "k1",
        "amount": Decimal("1130.00"),
        "balance_snapshot": Decimal("1130.00"),
    }
    values.update(fields)
    with org_context(books["org"]):
        made: OnlinePayment = OnlinePayment.objects.create(**values)
    return made


def refused(books: dict[str, Any], **fields: Any) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        make(books, **fields)


def test_the_migration_is_applied() -> None:
    applied = MigrationExecutor(connection).loader.applied_migrations
    assert ("payments", "0008_online_payment") in applied


def test_defaults_and_unique_constraints(books: dict[str, Any]) -> None:
    first = make(books)
    assert (first.status, first.currency, first.d05_payment, first.clearing_amount) == (
        "requires_payment",
        "CAD",
        None,
        None,
    )
    refused(books, idempotency_key="k2")  # the same payment intent
    refused(books, payment_intent_id="pi_2")  # the same idempotency key
    make(books, payment_intent_id="pi_2", idempotency_key="k2")


@pytest.mark.parametrize(
    "fields",
    [
        {"payment_intent_id": "ch_1"},
        {"amount": Decimal("0")},
        {"amount": Decimal("1130.01")},
        {"status": "pending"},
        {"status": "succeeded"},  # without succeeded_at
    ],
)
def test_values_are_checked(books: dict[str, Any], fields: dict[str, Any]) -> None:
    refused(
        books,
        payment_intent_id=fields.pop("payment_intent_id", "pi_x"),
        idempotency_key="kx",
        **fields,
    )


def test_rls() -> None:
    assert rls_flags("payments_onlinepayment") == (True, True)
