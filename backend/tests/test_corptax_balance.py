"""G-08-T09 — step 7: instalments / credits paid (manual entry now; G-09 later) and the balance
owing or refund: balance = tax − paid."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.corptax.models import CorptaxError, InstalmentPayment
from numo9.corptax.payments import add_payment, payments_of, remove_payment
from numo9.corptax.rates import rules
from numo9.corptax.steps import Payment, add_months, balance_steps
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

D = Decimal
DEC31 = dt.date(2026, 12, 31)


def balance(paid: list[str], *, small: bool = True, income: str = "170000.00") -> Any:
    return balance_steps(
        federal=D("15300.00"),
        provincial=D("4583.01"),
        payments=tuple(Payment(dt.date(2026, 3 * (i + 1), 28), D(a)) for i, a in enumerate(paid)),
        year_end=DEC31,
        ccpc_small_business=small,
        taxable_income=D(income),
        rules=rules(),
    )


def test_balance_is_tax_minus_paid() -> None:
    steps = balance(["4500.00"] * 4)
    assert (steps.total_tax, steps.paid, steps.balance) == (
        D("19883.01"),
        D("18000.00"),
        D("1883.01"),
    )
    assert steps.as_dict()["position"] == "owing"
    assert steps.due_date == dt.date(2027, 3, 31) and steps.due_months == 3


def test_refund_position_and_two_month_due_day() -> None:
    steps = balance(["10000.00", "10000.00"], small=False)
    assert steps.balance == D("-116.99") and steps.as_dict()["position"] == "refund"
    assert steps.due_date == dt.date(2027, 2, 28)
    assert balance([], income="500000.01").due_months == 2
    assert balance(["19883.01"]).as_dict()["position"] == "nil"


def test_add_months_keeps_month_end() -> None:
    assert add_months(dt.date(2026, 3, 31), 2) == dt.date(2026, 5, 31)
    assert add_months(dt.date(2026, 3, 15), 2) == dt.date(2026, 5, 15)
    assert add_months(dt.date(2027, 12, 31), 2) == dt.date(2028, 2, 29)


@pytest.mark.django_db
def test_manual_payments_are_stored_audited_and_removable() -> None:
    from numo9.audit.models import AuditEvent

    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    first = add_payment(
        org, 2026, paid_on=dt.date(2026, 3, 31), amount=D("4500.00"), reference="Q1"
    )
    add_payment(org, 2026, paid_on=dt.date(2026, 6, 30), amount=D("4500.00"))
    add_payment(org, 2025, paid_on=dt.date(2025, 6, 30), amount=D("99.00"))
    assert [p.amount for p in payments_of(org, 2026)] == [D("4500.00"), D("4500.00")]
    remove_payment(org, first.public_id)
    assert [p.paid_on for p in payments_of(org, 2026)] == [dt.date(2026, 6, 30)]
    with pytest.raises(CorptaxError) as error:
        add_payment(org, 2026, paid_on=DEC31, amount=D("0"))
    assert error.value.error_dict["amount"][0].code == "tax.corporate.payment_amount"
    with org_context(org):
        assert AuditEvent.objects.filter(object_type="corptax.InstalmentPayment").exists()
        fed = InstalmentPayment(
            organisation=org, tax_year=2026, paid_on=DEC31, amount=D("1"), source="tax_payments"
        )
        fed.save()
    with pytest.raises(CorptaxError):
        remove_payment(org, fed.public_id)
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        InstalmentPayment(organisation=org, tax_year=2026, paid_on=DEC31, amount=D("-1")).save()
    with org_context(Organisation.objects.create(name="Other Co.")):
        assert not InstalmentPayment.objects.exists()
