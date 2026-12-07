"""P-03-T02 — ``ServicePurchase`` (org, practice, service, price snapshot, tax snapshot,
checkout_session_id unique, status, invoice / bill / engagement links). Acceptance: unique session
(migration test).

Covers: the migration is applied; defaults; a Checkout session id and an idempotency key are each
used once, while purchases not yet given a session (null) don't collide; the session id format;
total = subtotal + tax; status / bill outcome values; fulfilled needs its time; it is a practice
record (practice-scoped manager), not under the organisation's row-level security.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import override_settings

from numo9.payments.models import ServicePurchase
from numo9.tenancy.context import practice_context
from tests.item_helpers import rls_flags
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway
from tests.shop_helpers import ShopWorld

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def w() -> ShopWorld:
    return ShopWorld()


def make(w: ShopWorld, **fields: Any) -> ServicePurchase:
    values: dict[str, Any] = {
        "practice": w.firm,
        "organisation": w.maple,
        "service": w.year_end,
        "gateway": w.gateway,
        "billing_organisation": w.books,
        "description": "T2 year-end package",
        "billing_type": "one_off",
        "unit_price": D("1850.00"),
        "subtotal": D("1850.00"),
        "tax_code": "sales.ON.standard",
        "tax_lines": [{"key": "hst_on", "name": "HST", "rate": "13", "amount": "240.50"}],
        "tax_total": D("240.50"),
        "total": D("2090.50"),
        "checkout_session_id": "cs_test_1",
        "idempotency_key": "k1",
    }
    values.update(fields)
    row = ServicePurchase(**values)
    with practice_context(w.firm):
        row.save()
    return row


def refused(w: ShopWorld, **fields: Any) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        make(w, **fields)


def test_the_migration_is_applied() -> None:
    applied = MigrationExecutor(connection).loader.applied_migrations
    assert ("payments", "0011_service_purchase") in applied


def test_defaults_and_a_session_is_fulfilled_once(w: ShopWorld) -> None:
    first = make(w)
    assert (first.status, first.currency, first.quantity, first.bill_outcome) == (
        "open",
        "CAD",
        D("1"),
        "",
    )
    assert first.invoice is None and first.bill is None and first.engagement is None
    refused(w, idempotency_key="k2")  # the same Checkout session
    refused(w, checkout_session_id="cs_test_2")  # the same idempotency key
    make(w, checkout_session_id="cs_test_2", idempotency_key="k2")
    # Not yet given a session: no collision between them.
    make(w, checkout_session_id=None, idempotency_key="k3")
    make(w, checkout_session_id=None, idempotency_key="k4")


@pytest.mark.parametrize(
    "fields",
    [
        {"checkout_session_id": "pi_1"},
        {"total": D("2090.49")},
        {"status": "paid"},
        {"status": "fulfilled"},  # without fulfilled_at
        {"bill_outcome": "maybe"},
        {"quantity": D("0")},
    ],
)
def test_values_are_checked(w: ShopWorld, fields: dict[str, Any]) -> None:
    refused(
        w,
        checkout_session_id=fields.pop("checkout_session_id", "cs_x"),
        idempotency_key="kx",
        **fields,
    )


def test_a_practice_record() -> None:
    assert rls_flags("payments_servicepurchase") == (False, False)
    with pytest.raises(Exception):  # noqa: B017 — the scoped manager needs a practice
        list(ServicePurchase.objects.all())
