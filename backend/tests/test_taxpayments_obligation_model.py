"""G-09-T03 — the TaxObligation read model. Acceptance: the natural key is unique (migration test).
Also: balance and status kept by save, DB checks, RLS."""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction

from numo9.taxpayments.models import TaxObligation
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.item_helpers import rls_flags
from tests.taxpayment_helpers import obligation

pytestmark = pytest.mark.django_db


def test_migration_rls_and_unique_natural_key() -> None:
    assert rls_flags("taxpayments_taxobligation") == (True, True)
    a = Organisation.objects.create(name="A Co.")
    b = Organisation.objects.create(name="B Co.")
    obligation(a)
    obligation(b)  # the same natural key in another organisation is fine
    with org_context(a), pytest.raises(IntegrityError), transaction.atomic():
        TaxObligation.objects.bulk_create(
            [
                TaxObligation(
                    organisation=a,
                    kind="gst_hst",
                    agency="cra",
                    label="dup",
                    due_date="2026-10-31",
                    amount_due=Decimal("1"),
                    source_type="test",
                    natural_key="gst_hst:test-q3",
                )
            ]
        )


@pytest.mark.parametrize(
    ("due", "elsewhere", "paid", "balance", "status"),
    [
        ("1234.56", "0", "0", "1234.56", "owing"),
        ("1234.56", "200.00", "34.56", "1000.00", "partly_paid"),
        ("1234.56", "0", "1234.56", "0.00", "paid"),
        ("-412.10", "0", "0", "-412.10", "refund_expected"),
        ("0", "0", "0", "0.00", "nothing_owing"),
    ],
)
def test_balance_and_status_kept_by_save(
    due: str, elsewhere: str, paid: str, balance: str, status: str
) -> None:
    a = Organisation.objects.create(name="A Co.")
    row = obligation(
        a,
        amount_due=Decimal(due),
        paid_elsewhere=Decimal(elsewhere),
        amount_paid=Decimal(paid),
    )
    assert (row.balance, row.status) == (Decimal(balance), status)


def test_db_checks() -> None:
    a = Organisation.objects.create(name="A Co.")
    for bad in ({"kind": "vat"}, {"agency": "irs"}, {"amount_paid": Decimal("-1")}):
        with pytest.raises(IntegrityError), transaction.atomic():
            obligation(a, natural_key=f"k-{next(iter(bad))}", **bad)
