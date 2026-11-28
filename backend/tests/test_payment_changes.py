"""D-05-T05 — unallocate / reallocate customer payment allocations with audit; deleting a
reconciled payment is refused.

Acceptance (unit): deleting a reconciled payment → 409 naming the reconciliation. Also: unallocate
and reallocate write audit events and keep invoices' balances right; a refused reallocation
changes nothing; freed money is never counted twice (the credit a payment left is the credit's);
an unreconciled payment deletes (voided, journal reversed, allocations removed, credit
withdrawn); a used credit, a void payment and a missing reason are refused."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.audit.models import AuditEvent
from numo9.banking.reconciliation.find import find_and_match
from numo9.banking.reconciliation.matching import unreconcile
from numo9.ledger.models import JournalStatus
from numo9.sales.allocations import AllocationRefused, allocate, open_balance
from numo9.sales.models import CustomerCredit, CustomerPayment, PaymentStatus
from numo9.sales.payment_changes import (
    PaymentChangeRefused,
    delete_payment,
    reallocate_payment,
    unallocate_payment,
)
from numo9.sales.receipts import apply_credit, receive_payment
from numo9.tenancy.context import org_context
from tests.reconciliation_helpers import DAY, books, invoice, line

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def made() -> dict[str, Any]:
    return books()


def _pay(made: dict[str, Any], amount: str, plan: Any = None) -> CustomerPayment:
    with org_context(made["org"]):
        customer = made["customers"]["ON"]
    return receive_payment(customer, made["bank"], DAY, D(amount), made["owner"], allocations=plan)


def _owed(made: dict[str, Any], *invoices: Any) -> list[D]:
    with org_context(made["org"]):
        for item in invoices:
            item.refresh_from_db()
        return [open_balance(item) for item in invoices]


def test_unallocate_with_audit(made: dict[str, Any]) -> None:
    owed = invoice(made, "100.00")  # 113.00
    paid = _pay(made, "113.00")
    with org_context(made["org"]):
        row = paid.allocations.get()
    removed = unallocate_payment(row, made["owner"], reason="Wrong invoice")
    assert removed.reversed_at is not None and _owed(made, owed) == [D("113.00")]
    with org_context(made["org"]):
        event = AuditEvent.objects.get(action="sales.allocation.removed")
        assert event.meta["reason"] == "Wrong invoice" and event.meta["amount"] == "113.00"
        paid.refresh_from_db()
        assert paid.unallocated == D("113.00")
    with pytest.raises(PaymentChangeRefused) as again:
        unallocate_payment(row, made["owner"])
    assert again.value.code == "sales.allocation.already_removed"


def test_reallocate_moves_the_money(made: dict[str, Any]) -> None:
    first, second = invoice(made, "100.00"), invoice(made, "100.00")
    paid = _pay(made, "113.00", plan=[(first, D("113.00"))])
    with org_context(made["org"]):
        row = paid.allocations.get()
    with pytest.raises(AllocationRefused):
        reallocate_payment(row, [(second, D("113.01"))], made["owner"])
    assert _owed(made, first, second) == [D("0.00"), D("113.00")]  # the refusal changed nothing
    made_rows = reallocate_payment(row, [(second, D("113.00"))], made["owner"], reason="Moved")
    assert [r.invoice_id for r in made_rows] == [second.pk]
    assert _owed(made, first, second) == [D("113.00"), D("0.00")]
    with org_context(made["org"]):
        event = AuditEvent.objects.get(action="sales.allocation.reallocated")
        assert event.meta["from"]["invoice"] == str(first.public_id)
        assert event.meta["to"] == [{"invoice": str(second.public_id), "amount": "113.00"}]


def test_freed_money_is_not_counted_twice(made: dict[str, Any]) -> None:
    first, second = invoice(made, "100.00"), invoice(made, "100.00")
    paid = _pay(made, "150.00", plan=[(first, D("113.00"))])  # 37.00 left as a credit
    with org_context(made["org"]):
        credit = CustomerCredit.objects.get(payment=paid)
    assert credit.amount == D("37.00")
    with pytest.raises(AllocationRefused) as refused:
        allocate(paid, [(second, D("37.00"))], made["owner"])
    assert refused.value.code == "sales.allocation.over_source"
    apply_credit(credit, second, D("37.00"), made["owner"])  # the credit's to use
    assert _owed(made, second) == [D("76.00")]


def test_reconciled_payment_delete_409_names_the_reconciliation(made: dict[str, Any]) -> None:
    owed = invoice(made, "100.00")
    stmt = line(made, "113.00", "MOBILE DEPOSIT")
    match = find_and_match([stmt], invoices=[(owed, D("113.00"))], user=made["owner"])
    with org_context(made["org"]):
        payment = CustomerPayment.objects.get()
    with pytest.raises(PaymentChangeRefused) as refused:
        delete_payment(payment, made["owner"], reason="Bounced")
    error = refused.value
    assert (error.code, error.http_status) == ("sales.payment.reconciled", 409)
    assert error.data["reconciliation"] == str(match.public_id)
    assert error.data["statement_lines"] == [str(stmt.public_id)]
    message = error.messages[0]
    assert "reconciled with the TD Chequing statement line of 2026-06-15" in message
    assert str(match.public_id) in message and "Unreconcile it first" in message

    unreconcile(match, reason="The cheque bounced", user=made["owner"])
    voided = delete_payment(payment, made["owner"], reason="Bounced")
    assert voided.status == PaymentStatus.VOID
    assert _owed(made, owed) == [D("113.00")]
    with org_context(made["org"]):
        assert voided.journal_entry is not None
        voided.journal_entry.refresh_from_db()
        assert voided.journal_entry.status == JournalStatus.REVERSED
        assert AuditEvent.objects.filter(action="sales.payment.deleted").count() == 1
    with pytest.raises(PaymentChangeRefused) as twice:
        delete_payment(payment, made["owner"], reason="again")
    assert twice.value.code == "sales.payment.void"


def test_delete_refusals_and_credit_withdrawn(made: dict[str, Any]) -> None:
    first, second = invoice(made, "100.00"), invoice(made, "100.00")
    used = _pay(made, "150.00", plan=[(first, D("113.00"))])
    with org_context(made["org"]):
        credit = CustomerCredit.objects.get(payment=used)
    apply_credit(credit, second, D("10.00"), made["owner"])
    with pytest.raises(PaymentChangeRefused) as blocked:
        delete_payment(used, made["owner"], reason="Duplicate")
    assert blocked.value.code == "sales.payment.credit_used"
    with pytest.raises(PaymentChangeRefused) as reason:
        delete_payment(used, made["owner"], reason=" ")
    assert (reason.value.code, reason.value.http_status) == ("sales.payment.reason_required", 400)

    prepaid = _pay(made, "50.00", plan=[])
    delete_payment(prepaid, made["owner"], reason="Entered twice")
    with org_context(made["org"]):
        left = CustomerCredit._base_manager.get(payment=prepaid)
        assert left.deleted_at is not None
