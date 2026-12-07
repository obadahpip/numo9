"""Loaders — payments and allocations on invoices / credit notes (T-01-T37, via D-05) and on
bills / supplier credits (T-01-T39, via E-06), from the account transactions export.

Xero lists each payment under the bank account it went through, as a **Receivable Payment** /
**Payable Payment** (and Overpayment / Prepayment) line with the contact and a reference. Each
such line on a bank account (from the conversion date on) becomes one payment:

- **received** — ``sales.receipts.receive_payment``: allocated first to the invoices whose number
  the reference or description names, then to the customer's other open invoices oldest due
  first (``sales.allocations`` rules: never more than an invoice's open balance), only invoices
  dated on or before the payment (an allocation never predates its invoice); what is left
  is kept as the customer's credit — an **overpayment** when part of it paid invoices, a
  **prepayment** when none did (D-05-T04). A partial payment leaves the invoice Partially paid.
- **paid** — ``purchases.bill_payments.pay_bill`` per bill, allocated the same way; money paid
  beyond the supplier's open bills is refused for that line with the amount (Numo9 keeps no
  supplier prepayment from a payment).
- **credit notes / supplier credits** Xero shows as paid (allocated, no refund) are applied to
  the contact's open invoices / bills dated on or before the credit, oldest due first
  (``apply_credit_note`` / ``apply_to_bills``).

The bank account is the line's account's F-01 profile (``banks.bank_for``). Lock dates (bank and
AR / AP) and every posting rule apply. Payments are matched again on re-import by bank account,
date, amount, reference and contact (``ExternalRef``): linked → skip.
"""

from __future__ import annotations

import re
from collections import Counter
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.ledger.renumber import acting_as

from .. import refs
from ..dryrun import LoaderReport
from ..models import ExportType, ImportBatch
from . import common
from .banks import bank_for
from .common import ZERO, LoadError, SourceRow

RECEIVED = ("receivable payment", "receivable overpayment", "receivable prepayment")
PAID = ("payable payment", "payable overpayment", "payable prepayment")
_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-_/.]*")


def payment_rows(batch: ImportBatch, sources: tuple[str, ...]) -> list[tuple[SourceRow, Any]]:
    """(row, bank ledger account) of the payment lines on bank accounts from the conversion."""
    cache: dict[str, Any] = {}
    found = []
    for row in common.rows(batch, ExportType.ACCOUNT_TRANSACTIONS):
        if row.text("source").casefold() not in sources:
            continue
        day = row.day("date")
        if day is None or day < batch.conversion_date:
            continue
        account = common.account(batch, row.text("account_code"), cache)
        if account is not None and account.is_bank:
            found.append((row, account))
    return found


def payment_key(row: SourceRow, account: Any, seen: Counter[str]) -> str:
    base = "|".join(
        (
            account.code,
            row.text("date"),
            format(row.amount("debit") - row.amount("credit"), "f"),
            row.text("reference"),
            common.name_key(row.text("contact")),
        )
    )
    seen[base] += 1
    return f"{base}#{seen[base]}"


def named(documents: list[Any], row: SourceRow, number: str) -> list[Any]:
    words = {
        t.casefold() for t in _TOKEN.findall(f"{row.text('reference')} {row.text('description')}")
    }
    return [d for d in documents if str(getattr(d, number) or "").casefold() in words]


def by(documents: list[Any], day: Any) -> list[Any]:
    """The documents dated on or before ``day``: a payment or credit dated ``day`` can't be
    allocated to a document that didn't exist yet (the allocation would predate it)."""
    return [d for d in documents if d.date <= day]


def plan_for(
    documents: list[Any], open_of: Any, wanted: list[Any], amount: Decimal
) -> list[tuple[Any, Decimal]]:
    left = amount
    plan: list[tuple[Any, Decimal]] = []
    ordered = wanted + [d for d in documents if d not in wanted]
    for document in ordered:
        if left <= ZERO:
            break
        take = min(left, open_of(document))
        if take > ZERO:
            plan.append((document, take))
            left -= take
    return plan


def _received(batch: ImportBatch, row: SourceRow, account: Any, person: Any) -> Any:
    from numo9.sales.allocations import open_balance, open_invoices
    from numo9.sales.receipts import receive_payment

    amount = row.amount("debit") - row.amount("credit")
    if amount <= ZERO:
        raise LoadError(
            _("A refund to a customer (%(amount)s): record it on the credit note in Numo9.")
            % {"amount": format(-amount, "f")}
        )
    contact = _contact(batch, row)
    day = row.day("date") or batch.conversion_date
    invoices = by(open_invoices(contact), day)
    plan = plan_for(invoices, open_balance, named(invoices, row, "number"), amount)
    return receive_payment(
        contact,
        bank_for(account, user=person),
        day,
        amount,
        person,
        allocations=plan,
        reference=row.text("reference")[:255],
    )


def _paid(batch: ImportBatch, row: SourceRow, account: Any, person: Any) -> Any:
    from numo9.purchases.bill_payments import open_bills, pay_bill

    amount = row.amount("credit") - row.amount("debit")
    if amount <= ZERO:
        raise LoadError(
            _("A refund from a supplier (%(amount)s): record it on the supplier credit in Numo9.")
            % {"amount": format(-amount, "f")}
        )
    contact = _contact(batch, row)
    day = row.day("date") or batch.conversion_date
    bills = by(open_bills(contact), day)
    owed = lambda bill: Decimal(bill.amount_due)  # noqa: E731
    wanted = named(bills, row, "supplier_invoice_no") or named(bills, row, "number")
    plan = plan_for(bills, owed, wanted, amount)
    left = amount - sum((part for _b, part in plan), ZERO)
    if left > ZERO:
        raise LoadError(
            _(
                "%(amount)s of this payment to %(supplier)s pays no open bill: Numo9 doesn't keep "
                "a supplier prepayment from a payment — enter the bill or a supplier credit first."
            )
            % {"amount": format(left, "f"), "supplier": contact.display_name}
        )
    bank = bank_for(account, user=person)
    made = [
        pay_bill(
            bill,
            bank,
            day,
            part,
            person,
            row.text("reference")[:255],
        )
        for bill, part in plan
    ]
    return made[0]


def _contact(batch: ImportBatch, row: SourceRow) -> Any:
    contact = common.contact(batch, "", row.text("contact"))
    if contact is None:
        raise LoadError(
            _("%(contact)s isn't among the imported contacts.") % {"contact": row.text("contact")}
        )
    return contact


def paid_credits(batch: ImportBatch, *, sales: bool) -> list[tuple[SourceRow, Any]]:
    """(header row, credit) of the credit notes / supplier credits Xero shows as paid."""
    export_type = ExportType.SALES_INVOICES if sales else ExportType.BILLS
    from .documents import Kind, group_key, grouped

    kind = Kind(sales, True)
    model, _line = kind.models()
    found = []
    for rows in grouped(batch, export_type, sales):
        header = rows[0]
        if header.text("document_type") != "credit_note" or header.text("status") != "paid":
            continue
        credit = refs.target_of(model, kind.external_type, group_key(header, sales))
        if credit is not None:
            found.append((header, credit))
    return found


def _apply_credit(credit: Any, person: Any, *, sales: bool) -> str:
    """Apply a credit Xero allocated to the contact's open documents, oldest due first."""
    left = Decimal(credit.total) - Decimal(credit.amount_applied or 0)
    with acting_as(person):
        if sales:
            from numo9.sales.allocations import open_balance, open_invoices
            from numo9.sales.credit_notes import apply_credit_note

            plan = plan_for(by(open_invoices(credit.contact), credit.date), open_balance, [], left)
            if plan:
                apply_credit_note(credit, plan, person, date=credit.date)
        else:
            from numo9.purchases.bill_payments import open_bills
            from numo9.purchases.supplier_credits import apply_to_bills

            bills = by(open_bills(credit.contact), credit.date)
            plan = plan_for(bills, lambda b: Decimal(b.amount_due), [], left)
            if plan:
                apply_to_bills(credit, plan, person, date=credit.date)
    return "update" if plan else "skip"


def load(batch: ImportBatch, context: dict[str, Any], *, sales: bool, name: str) -> LoaderReport:
    from numo9.purchases.models import BillPayment
    from numo9.sales.models import CustomerPayment

    report = LoaderReport(name)
    person = common.person(batch, context)
    external_type = "receivable_payment" if sales else "payable_payment"
    model: Any = CustomerPayment if sales else BillPayment
    seen: Counter[str] = Counter()
    total = ZERO
    # In date order, as Xero did them: a credit allocated before a payment is applied first.
    events: list[tuple[Any, int, SourceRow, Any, str]] = []
    for source, account in payment_rows(batch, RECEIVED if sales else PAID):
        events.append((source.day("date"), 1, source, account, payment_key(source, account, seen)))
    for header, credit in paid_credits(batch, sales=sales):
        events.append((credit.date, 0, header, credit, ""))
    for _day, order, source, target, key in sorted(events, key=lambda e: (e[0], e[1], e[2].row)):
        if order == 0:

            def apply(credit: Any = target) -> str:
                return _apply_credit(credit, person, sales=sales)

            common.each(batch, report, source, apply)
            continue

        def write(row: SourceRow = source, account: Any = target, key: str = key) -> str:
            nonlocal total
            if refs.target_of(model, external_type, key) is not None:
                return "skip"
            with acting_as(person):
                payment = (_received if sales else _paid)(batch, row, account, person)
            common.link(batch, payment, external_type, key)
            common.written(batch, row, payment)
            total += abs(row.amount("debit") - row.amount("credit"))
            return "create"

        common.each(batch, report, source, write)
    report.totals = {"total": format(total, "f")}
    return report
