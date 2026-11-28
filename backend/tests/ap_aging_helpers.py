"""A historical payables fixture for the K-03 aging tests (open items as at a date), the AP twin of
``ar_aging_helpers``.

Suppliers Cedar Supply Co. (``supplier``) and Maple Hardware Ltd (``other``); no tax; 2026:

- **BILL A** — 500.00 from Cedar dated 1 May, due 31 May; paid 200.00 on 20 June and 300.00 on
  10 July (the second payment is after the 30 June as-at date);
- **BILL B** — 1,000.00 from Cedar dated 1 June, due 1 July, with a 10 % holdback (100.00)
  released on 5 July;
- **BILL C** — 250.00 from Maple dated 15 March, due 14 April: unpaid — 77 days past due on
  30 June;
- **BILL D** — 400.00 from Cedar dated 15 July (after the as-at date);
- a **supplier credit** of 80.00 from Cedar dated 25 June, 30.00 of it applied to BILL B on 3 July.

As at 30 June: A 300.00 (1–30), B 900.00 (current: the holdback is still held), C 250.00
(61–90) and the credit −80.00 (current, no due date) — total 1,370.00.

Bill payments post the way E-06-T02 will (Dr AP / Cr bank, the supplier on the AP line, the bill's
``amount_paid`` raised): ``pay_bill``.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.ledger.models import Account, JournalType, SystemRole
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.purchases.bill_posting import approve, release_holdback
from numo9.purchases.models import (
    Bill,
    BillPayment,
    BillPaymentStatus,
    BillStatus,
    HoldbackType,
    PaymentMethod,
    SupplierCredit,
    SupplierCreditLine,
)
from numo9.purchases.supplier_credits import apply_to_bills
from numo9.purchases.supplier_credits import approve as approve_credit
from numo9.purchases.supplier_credits import recalculate as recalculate_credit
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill
from tests.payment_helpers import payment_books

D = Decimal
AS_AT = dt.date(2026, 6, 30)


def pay_bill(books: dict[str, Any], paid: Bill, day: dt.date, amount: str) -> BillPayment:
    """A posted bill payment from the chequing account (module docstring)."""
    org = books["org"]
    value = D(amount)
    with org_context(org):
        ap = Account.objects.get(system_role=SystemRole.AP)
        entry = post_journal(
            JournalSpec(
                date=day,
                type=JournalType.PAYMENT,
                narration=f"Payment {paid.number}",
                source_type="purchases.bill_payment",
                source_id=str(paid.public_id),
                lines=(
                    LineSpec(ap, debit=value, contact=paid.contact),
                    LineSpec(books["bank"].gl_account, credit=value, contact=paid.contact),
                ),
            ),
            organisation=org,
            user=books["owner"],
            module="ap",
        )
        payment = BillPayment(
            organisation=org,
            bill=paid,
            contact=paid.contact,
            bank_account=books["bank"],
            method=PaymentMethod.BANK,
            date=day,
            amount=value,
            status=BillPaymentStatus.POSTED,
            journal_entry=entry,
        )
        payment.save()
        locked = Bill._base_manager.get(pk=paid.pk)
        locked.amount_paid = D(locked.amount_paid) + value
        locked.status = BillStatus.PAID if locked.amount_due <= 0 else BillStatus.PARTIALLY_PAID
        locked.save(update_fields=["amount_paid", "status"])
    return payment


def posted_bill(books: dict[str, Any], price: str, day: dt.date, due: dt.date, **kw: Any) -> Bill:
    made = bill(
        books,
        [("1", price)],
        date=day,
        due_date=due,
        supplier_invoice_no=kw.pop("number"),
        **kw,
    )
    return approve(made, books["owner"])


def supplier_credit(
    books: dict[str, Any], price: str, day: dt.date, supplier: str = "supplier"
) -> SupplierCredit:
    org = books["org"]
    with org_context(org):
        credit = SupplierCredit(
            organisation=org,
            contact=books[supplier],
            date=day,
            tax_mode="no_tax",
            supplier_reference=f"SC-{day:%m%d}",
        )
        credit.save()
        SupplierCreditLine(
            organisation=org,
            document=credit,
            description="Returned goods",
            quantity=D("1"),
            unit_price=D(price),
            account=books["expense"],
        ).save()
        recalculate_credit(credit)
    return approve_credit(credit, books["owner"])


def fund(
    books: dict[str, Any], amount: str = "10000.00", day: dt.date = dt.date(2026, 1, 2)
) -> None:
    """Owner's money into the chequing account, so payments never take it below zero."""
    org = books["org"]
    with org_context(org):
        equity = Account.objects.filter(type="equity", system_role="").order_by("code").first()
        assert equity is not None
        post_journal(
            JournalSpec(
                date=day,
                narration="Owner's contribution",
                lines=(
                    LineSpec(books["bank"].gl_account, debit=D(amount)),
                    LineSpec(equity, credit=D(amount)),
                ),
            ),
            organisation=org,
            user=books["owner"],
        )


def historical_payables() -> dict[str, Any]:
    books = payment_books()
    fund(books)
    a = posted_bill(books, "500.00", dt.date(2026, 5, 1), dt.date(2026, 5, 31), number="A-1")
    b = posted_bill(
        books,
        "1000.00",
        dt.date(2026, 6, 1),
        dt.date(2026, 7, 1),
        number="B-1",
        holdback_type=HoldbackType.PERCENT,
        holdback_value=D("10"),
    )
    c = posted_bill(
        books,
        "250.00",
        dt.date(2026, 3, 15),
        dt.date(2026, 4, 14),
        number="C-1",
        supplier="other",
    )
    d = posted_bill(books, "400.00", dt.date(2026, 7, 15), dt.date(2026, 8, 14), number="D-1")
    pay_bill(books, a, dt.date(2026, 6, 20), "200.00")
    pay_bill(books, a, dt.date(2026, 7, 10), "300.00")
    release_holdback(b, books["owner"], date=dt.date(2026, 7, 5))
    credit = supplier_credit(books, "80.00", dt.date(2026, 6, 25))
    with org_context(books["org"]):
        b = Bill._base_manager.get(pk=b.pk)
    apply_to_bills(credit, [(b, D("30.00"))], books["owner"], date=dt.date(2026, 7, 3))
    with org_context(books["org"]):
        for made in (a, b, c, d, credit):
            made.refresh_from_db()
    books.update({"a": a, "b": b, "c": c, "d": d, "credit": credit})
    return books
