"""P-04-T02 — PaymentMandate: Stripe ids, status, display last 4 and bank name only.
Acceptance: no raw bank data columns (schema review + test).

Covers: the table's columns (read from the database) have no account / transit / institution /
routing / card number, expiry or security-code column, and the only digits shown are
display_last4 (4 characters, digits only — a longer or non-digit value is refused by the database);
Stripe id formats (cus_, seti_, pm_), status and method values; one ACTIVE mandate per contact and
method while setup-pending rows can coexist; a setup intent and a setup-link hash are unique;
migration applied.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.db import DataError, IntegrityError, connection, transaction

from numo9.payments.models import PaymentMandate
from numo9.tenancy.context import org_context
from tests.paylink_helpers import invoice_books

pytestmark = pytest.mark.django_db
FORBIDDEN = (
    "account_number",
    "transit",
    "institution",
    "routing",
    "card_number",
    "pan",
    "cvc",
    "cvv",
    "exp_month",
    "exp_year",
    "expiry",
    "iban",
    "fingerprint",
)


@pytest.fixture
def books() -> dict[str, Any]:
    from django.test import override_settings

    from tests.payments_helpers import FAKE_PATH, FakeConnectGateway

    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        return invoice_books()


def make(books: dict[str, Any], **fields: Any) -> PaymentMandate:
    with org_context(books["org"]):
        made: PaymentMandate = PaymentMandate.objects.create(
            organisation=books["org"],
            contact=books["customer"],
            gateway=books["gateway"],
            **fields,
        )
    return made


def test_no_raw_bank_data_columns() -> None:
    with connection.cursor() as cursor:
        columns = [
            column.name
            for column in connection.introspection.get_table_description(
                cursor, PaymentMandate._meta.db_table
            )
        ]
    assert "display_last4" in columns and "bank_name" in columns
    assert [c for c in columns if any(word in c for word in FORBIDDEN)] == []
    last4 = PaymentMandate._meta.get_field("display_last4")
    assert last4.max_length == 4


def test_formats_and_one_active_per_contact_and_method(books: dict[str, Any]) -> None:
    active = make(
        books,
        status="active",
        stripe_customer_id="cus_1",
        setup_intent_id="seti_1",
        payment_method_id="pm_1",
        mandate_id="mandate_1",
        display_last4="6789",
        bank_name="TD Canada Trust",
    )
    assert str(active) == "TD Canada Trust •••• 6789" and active.is_active
    make(books, status="setup_pending")
    make(books, status="setup_pending")  # pending setup links can coexist
    make(books, status="active", method="card", display_last4="4242", bank_name="Visa")
    bad: list[dict[str, Any]] = [
        {"status": "active"},  # a second active PAD mandate
        {"display_last4": "12345"},
        {"display_last4": "12a4"},
        {"stripe_customer_id": "acct_1"},
        {"setup_intent_id": "pi_1"},
        {"payment_method_id": "card_1"},
        {"status": "unknown"},
        {"method": "sepa_debit"},
        {"setup_intent_id": "seti_1"},  # unique
        {"setup_token_hash": "x" * 64},
    ]
    for fields in bad:
        with pytest.raises((IntegrityError, DataError)), transaction.atomic():
            make(books, **fields)
    hashed = make(books, setup_token_hash="a" * 64)
    with pytest.raises(IntegrityError), transaction.atomic():
        make(books, setup_token_hash=hashed.setup_token_hash)
