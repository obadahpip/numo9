"""P-05-T02 — ``OnlineRefund`` and ``PaymentDispute``. Acceptance: unique ids (migration test).

Covers: the migration is applied; defaults; a Stripe refund id and an idempotency key are each
used once (refunds not yet sent to Stripe — null id — don't collide); a Stripe dispute id once;
id formats, positive amounts, status / reason / outcome values; both tables under the
organisation's row-level security.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import override_settings

from numo9.payments.models import OnlineRefund, PaymentDispute
from numo9.tenancy.context import org_context
from tests.item_helpers import rls_flags
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway
from tests.refund_helpers import paid_online

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def books() -> dict[str, Any]:
    return paid_online()


def refund(books: dict[str, Any], **fields: Any) -> OnlineRefund:
    values: dict[str, Any] = {
        "organisation": books["org"],
        "payment": books["payment"],
        "amount": D("100.00"),
        "stripe_refund_id": "re_1",
        "idempotency_key": "k1",
    }
    values.update(fields)
    with org_context(books["org"]):
        made: OnlineRefund = OnlineRefund.objects.create(**values)
    return made


def dispute(books: dict[str, Any], **fields: Any) -> PaymentDispute:
    values: dict[str, Any] = {
        "organisation": books["org"],
        "payment": books["payment"],
        "stripe_dispute_id": "dp_1",
        "amount": D("1130.00"),
    }
    values.update(fields)
    with org_context(books["org"]):
        made: PaymentDispute = PaymentDispute.objects.create(**values)
    return made


def refused(make: Any, books: dict[str, Any], **fields: Any) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        make(books, **fields)


def test_the_migration_is_applied() -> None:
    applied = MigrationExecutor(connection).loader.applied_migrations
    assert ("payments", "0012_refunds_disputes") in applied


def test_unique_ids(books: dict[str, Any]) -> None:
    first = refund(books)
    assert (first.status, first.reason, first.source, first.journal_entry) == (
        "pending",
        "requested_by_customer",
        "numo9",
        None,
    )
    refused(refund, books, idempotency_key="k2")  # the same Stripe refund
    refused(refund, books, stripe_refund_id="re_2")  # the same idempotency key
    refund(books, stripe_refund_id=None, idempotency_key="k3")
    refund(books, stripe_refund_id=None, idempotency_key="k4")
    opened = dispute(books)
    assert (opened.status, opened.outcome, opened.fee, opened.needs_response) == (
        "needs_response",
        "",
        D("0"),
        True,
    )
    refused(dispute, books)  # the same Stripe dispute


@pytest.mark.parametrize(
    ("make", "fields"),
    [
        (refund, {"stripe_refund_id": "ch_1"}),
        (refund, {"amount": D("0")}),
        (refund, {"status": "done"}),
        (refund, {"reason": "because"}),
        (dispute, {"stripe_dispute_id": "ch_1"}),
        (dispute, {"status": "open"}),
        (dispute, {"outcome": "draw"}),
        (dispute, {"fee": D("-1")}),
    ],
)
def test_values_are_checked(books: dict[str, Any], make: Any, fields: dict[str, Any]) -> None:
    base: dict[str, Any] = (
        {"idempotency_key": "kx", "stripe_refund_id": "re_x"}
        if make is refund
        else {"stripe_dispute_id": "dp_x"}
    )
    refused(make, books, **{**base, **fields})


def test_rls() -> None:
    assert rls_flags("payments_onlinerefund") == (True, True)
    assert rls_flags("payments_paymentdispute") == (True, True)
