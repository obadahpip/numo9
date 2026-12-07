"""G-09-T08 — the TaxPayment model with the partial unique index (one in-flight payment per
obligation). Acceptance: a second active payment → IntegrityError."""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction

from numo9.taxpayments.models import IN_FLIGHT
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.item_helpers import rls_flags
from tests.taxpayment_helpers import obligation, payment

pytestmark = pytest.mark.django_db


@pytest.fixture
def obl() -> object:
    return obligation(Organisation.objects.create(name="Maple & Pine Supply Co."))


@pytest.mark.parametrize("status", IN_FLIGHT)
def test_second_active_payment_is_an_integrity_error(obl: object, status: str) -> None:
    payment(obl, status=status)
    with pytest.raises(IntegrityError), transaction.atomic():
        payment(obl, status="initiated", attempt_no=2)


def test_final_payments_do_not_block_a_new_one(obl: object) -> None:
    payment(obl, status="failed", attempt_no=1, failure_reason="Rejected")
    payment(obl, status="cancelled", attempt_no=2)
    payment(
        obl,
        status="confirmed",
        attempt_no=3,
        amount=Decimal("200.00"),
        confirmation_no="4418015300",
    )
    payment(obl, status="initiated", attempt_no=4)  # a part payment of the rest


def test_rls_and_db_checks(obl: object) -> None:
    assert rls_flags("taxpayments_taxpayment") == (True, True)
    org = obl.organisation  # type: ignore[attr-defined]
    for bad in (
        {"amount": Decimal("0")},
        {"route": "cheque"},
        {"status": "lost"},
        {"status": "confirmed", "confirmation_no": ""},
    ):
        with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
            payment(obl, attempt_no=9, **bad)
    first = payment(obl)
    with pytest.raises(IntegrityError), transaction.atomic():  # the key is unique
        payment(obl, status="failed", idempotency_key=first.idempotency_key)
