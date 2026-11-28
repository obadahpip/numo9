"""Find & match (F-05-T06): search what a statement line may be, then match it — creating the
payment when it is an open invoice or bill.

``find_candidates(bank, q=, amount=, date_from=, date_to=, kinds=, limit=)`` searches three kinds:

- ``invoice`` — customers' open invoices (Approved, Sent, Partially paid with an open balance),
  by number, customer or reference; ``amount`` = the open balance;
- ``bill`` — suppliers' open bills (Awaiting payment, Partially paid, an amount due), by number,
  supplier invoice number or supplier; ``amount`` = the amount due. ``payable`` says whether a bill
  payment service is registered (``BILL_PAYERS``, below);
- ``ledger`` — the account's unreconciled ledger lines (``ledger.open_ledger_lines``), by
  description, narration or contact; ``amount`` = the signed amount.

``find_and_match(lines, ledger_refs=, invoices=, bills=, user=)`` — in **one transaction**: locks
and checks the statement lines (``matching.lock_lines``), checks that the targets total the lines
**before** writing anything (422 ``banking.reconcile.difference``), then

- **invoices** ``[(invoice, amount)]``: one customer payment per customer through the D-05
  payment service (``numo9.sales.receipts.receive_payment``) into the bank account, dated like the
  latest line, allocated exactly as given — a deposit for 3 invoices of one customer is one
  payment with 3 allocations; its bank line joins the match;
- **bills** ``[(bill, amount)]``: one payment per bill through the registered bill payment
  service; with none registered (E-06-T02, bill payment posting, isn't built yet) the match is
  refused with 422 ``banking.reconcile.bill_payment_unavailable`` and nothing is written;
- **ledger_refs**: existing unreconciled journal lines.

Invoices are paid by money in, bills by money out: an invoice counts **+amount**, a bill
**−amount** against the lines' signed total. Then ``matching.record_match`` (source *find*).

``BILL_PAYERS`` — the bill payment service registers
``pay(bill, bank_account, date, amount, user, reference) -> JournalEntry`` here (posted, with a
line on the bank account's ledger account); the first one is used.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext as _

from numo9.ledger.services import ACTING
from numo9.tenancy.context import org_context

from ..models import BankAccount, ReconciliationMatch, ReconciliationSource, StatementLine
from ..rules.conditions import fold
from .errors import ReconcileError
from .ledger import LedgerCandidate, candidates_of_entry, open_ledger_lines, resolve_ledger_refs
from .matching import _person, check_totals, lock_lines, money, record_match

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
KINDS = ("invoice", "bill", "ledger")

#: Bill payment services (module docstring).
BILL_PAYERS: list[Callable[..., Any]] = []


@dataclass
class FindResult:
    invoices: list[dict[str, Any]] = field(default_factory=list)
    bills: list[dict[str, Any]] = field(default_factory=list)
    ledger: list[LedgerCandidate] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "invoices": self.invoices,
            "bills": self.bills,
            "ledger_lines": [c.as_dict() for c in self.ledger],
        }


@dataclass
class Targets:
    """What a match points at besides the statement lines (find, split, create)."""

    ledger_refs: Sequence[Any] = ()
    invoices: Sequence[tuple[Any, Decimal]] = ()
    bills: Sequence[tuple[Any, Decimal]] = ()


def _amount(value: Any) -> Decimal:
    amount = Decimal(str(value))
    if amount <= ZERO or amount != amount.quantize(CENT):
        raise ReconcileError(
            _("Each amount to pay is more than 0.00, with at most 2 decimals."),
            code="banking.reconcile.target_amount_invalid",
        )
    return amount.quantize(CENT)


def _invoice_row(invoice: Any, owed: Decimal) -> dict[str, Any]:
    return {
        "id": str(invoice.public_id),
        "number": invoice.number,
        "contact": {"id": str(invoice.contact.public_id), "name": invoice.contact.display_name},
        "date": invoice.date.isoformat(),
        "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
        "total": money(invoice.total),
        "open_balance": money(owed),
    }


def _bill_row(bill: Any, due: Decimal) -> dict[str, Any]:
    return {
        "id": str(bill.public_id),
        "number": bill.number,
        "supplier_invoice_no": bill.supplier_invoice_no,
        "contact": {"id": str(bill.contact.public_id), "name": bill.contact.display_name},
        "date": bill.date.isoformat(),
        "due_date": bill.due_date.isoformat() if bill.due_date else None,
        "total": money(bill.total),
        "amount_due": money(due),
        "payable": bool(BILL_PAYERS),
    }


def _open_invoices(q: str, amount: Decimal | None, limit: int) -> list[dict[str, Any]]:
    from numo9.sales.allocations import OPEN_STATUSES, open_balance
    from numo9.sales.models import Invoice

    rows = Invoice.objects.filter(status__in=OPEN_STATUSES, deleted_at__isnull=True)
    if q:
        rows = rows.filter(
            Q(number__icontains=q)
            | Q(contact__display_name__icontains=q)
            | Q(reference__icontains=q)
        )
    found = []
    for invoice in rows.select_related("contact").order_by("due_date", "date", "pk"):
        owed = open_balance(invoice)
        if owed <= ZERO or (amount is not None and owed != amount):
            continue
        found.append(_invoice_row(invoice, owed))
        if len(found) >= limit:
            break
    return found


def _open_bills(q: str, amount: Decimal | None, limit: int) -> list[dict[str, Any]]:
    from numo9.purchases.models import Bill, BillStatus

    rows = Bill.objects.filter(
        status__in=(BillStatus.AWAITING_PAYMENT, BillStatus.PARTIALLY_PAID),
        deleted_at__isnull=True,
    )
    if q:
        rows = rows.filter(
            Q(number__icontains=q)
            | Q(supplier_invoice_no__icontains=q)
            | Q(contact__display_name__icontains=q)
        )
    found = []
    for bill in rows.select_related("contact").order_by("due_date", "date", "pk"):
        due = Decimal(bill.amount_due).quantize(CENT)
        if due <= ZERO or (amount is not None and due != amount):
            continue
        found.append(_bill_row(bill, due))
        if len(found) >= limit:
            break
    return found


def find_candidates(
    bank: BankAccount,
    *,
    q: str = "",
    amount: Decimal | None = None,
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    kinds: Iterable[str] = KINDS,
    limit: int = 50,
) -> FindResult:
    """Search open invoices, bills and unreconciled ledger lines (module docstring). ``amount``
    is compared without its sign for invoices and bills, signed for ledger lines."""
    wanted = set(kinds)
    text = (q or "").strip()
    result = FindResult()
    with org_context(bank.organisation):
        size = abs(amount) if amount is not None else None
        if "invoice" in wanted:
            result.invoices = _open_invoices(text, size, limit)
        if "bill" in wanted:
            result.bills = _open_bills(text, size, limit)
        if "ledger" in wanted:
            lines = open_ledger_lines(bank, date_from=date_from, date_to=date_to, amount=amount)
            if text:
                needle = fold(text)
                lines = [
                    c
                    for c in lines
                    if needle
                    in fold(f"{c.description} {c.narration} {c.contact} {' '.join(c.texts)}")
                ]
            result.ledger = lines[:limit]
    return result


def _invoices(items: Sequence[tuple[Any, Any]]) -> list[tuple[Any, Decimal]]:
    from numo9.sales.models import Invoice

    found = []
    for item, amount in items:
        invoice = item
        if not isinstance(item, Invoice):
            invoice = Invoice.objects.select_related("contact").filter(public_id=item).first()
        if invoice is None:
            raise ReconcileError(
                _("That invoice doesn't exist."), code="banking.reconcile.invoice_unknown"
            )
        found.append((invoice, _amount(amount)))
    return found


def _bills(items: Sequence[tuple[Any, Any]]) -> list[tuple[Any, Decimal]]:
    from numo9.purchases.models import Bill

    found = []
    for item, amount in items:
        bill = item
        if not isinstance(item, Bill):
            bill = Bill.objects.select_related("contact").filter(public_id=item).first()
        if bill is None:
            raise ReconcileError(
                _("That bill doesn't exist."), code="banking.reconcile.bill_unknown"
            )
        found.append((bill, _amount(amount)))
    return found


def _reference(lines: Sequence[StatementLine]) -> str:
    first = lines[0]
    return " ".join((first.reference or first.description or first.payee).split())[:100]


def _plan(
    bank: BankAccount, targets: Targets
) -> tuple[list[LedgerCandidate], list[tuple[Any, Decimal]], list[tuple[Any, Decimal]], Decimal]:
    existing = resolve_ledger_refs(bank, targets.ledger_refs)
    invoices = _invoices(targets.invoices)
    bills = _bills(targets.bills)
    planned = (
        sum((c.amount for c in existing), ZERO)
        + sum((a for _i, a in invoices), ZERO)
        - sum((a for _b, a in bills), ZERO)
    )
    return existing, invoices, bills, planned


def planned_total(bank: BankAccount, targets: Targets) -> Decimal:
    """What ``targets`` add up to, signed like a statement line (invoices +, bills −); reads
    only. The matched portion of a split."""
    return _plan(bank, targets)[3]


def resolve_targets(
    lines: Sequence[StatementLine],
    targets: Targets,
    *,
    user: Any = ACTING,
    extra: Decimal = ZERO,
) -> tuple[list[LedgerCandidate], dict[str, list[str]]]:
    """The ledger lines ``targets`` stand for — creating the invoice and bill payments — after
    checking that they total the locked ``lines`` (plus ``extra``, a split's new line). Returns
    the candidates and the public ids of what was created (``payments``, ``bill_payments``)."""
    bank = lines[0].bank_account
    existing, invoices, bills, planned = _plan(bank, targets)
    check_totals(sum((Decimal(line.amount) for line in lines), ZERO), planned + extra)
    if bills and not BILL_PAYERS:
        raise ReconcileError(
            _(
                "Paying a bill from the reconcile screen needs bill payments, which aren't "
                "available yet. Record the bill payment first, then match its transaction."
            ),
            code="banking.reconcile.bill_payment_unavailable",
            status=422,
        )
    person = _person(user)
    date = max(line.date for line in lines)
    reference = _reference(lines)
    created: dict[str, list[str]] = {"payments": [], "bill_payments": []}
    candidates = list(existing)
    by_customer: dict[Any, list[tuple[Any, Decimal]]] = defaultdict(list)
    for invoice, amount in invoices:
        by_customer[invoice.contact].append((invoice, amount))
    from numo9.sales.receipts import receive_payment

    for customer, plan in by_customer.items():
        payment = receive_payment(
            customer,
            bank,
            date,
            sum((a for _i, a in plan), ZERO),
            person,
            allocations=plan,
            reference=reference,
        )
        created["payments"].append(str(payment.public_id))
        candidates.extend(candidates_of_entry(bank, payment.journal_entry))
    for bill, amount in bills:
        entry = BILL_PAYERS[0](bill, bank, date, amount, person, reference)
        created["bill_payments"].append(str(entry.public_id))
        candidates.extend(candidates_of_entry(bank, entry))
    return candidates, created


def find_and_match(
    lines: Iterable[StatementLine],
    *,
    ledger_refs: Sequence[Any] = (),
    invoices: Sequence[tuple[Any, Any]] = (),
    bills: Sequence[tuple[Any, Any]] = (),
    user: Any = ACTING,
) -> ReconciliationMatch:
    """Match statement lines to invoices, bills and ledger lines (module docstring)."""
    items = list(lines)
    if not items:
        raise ReconcileError(
            _("Choose at least one statement line."), code="banking.reconcile.lines_required"
        )
    with org_context(items[0].organisation), transaction.atomic():
        locked = lock_lines(items)
        candidates, created = resolve_targets(
            locked, Targets(ledger_refs, invoices, bills), user=user
        )
        return record_match(
            locked, candidates, user=user, source=ReconciliationSource.FIND, meta=created
        )
