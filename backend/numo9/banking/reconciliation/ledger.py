"""The ledger side of reconciliation (F-05): journal lines posted to a bank account's ledger
account, as ``LedgerCandidate`` rows.

A **matchable** ledger line is a line on the bank account's ledger account, in the accounting
book (``both`` or ``accounting``), of a **posted** journal that is not a reversal and has not been
reversed (a voided spend and its reversal net to zero: neither is offered), and not already in an
active match. Its ``amount`` is signed like a statement line: debit − credit, so money in is
positive for every bank-account type (a card purchase is a credit to the card: negative).

People and the API name a journal line ``"<journal public id>:<line no>"`` (``LedgerRef``) —
journal lines have no public id of their own.

``open_ledger_lines(bank, ...)`` lists the matchable lines (optionally by date range and amount);
``resolve_ledger_refs(bank, refs)`` turns refs into candidates, refusing a line that is not on the
account (``banking.reconcile.ledger_line_unknown``), not posted or reversed
(``…ledger_line_not_posted``) or already matched (``…ledger_line_matched``, 409).
``candidates_of_entry(bank, entry)`` gives the bank-account lines of one journal (what a new
payment, spend or transfer adds to a match).

Each candidate carries what the suggestion engine compares: the contact on any line of the
journal, and its reference texts — the bank line's description, the narration and the source
document's reference (``SOURCE_TEXTS``: a bank transaction's or transfer's reference, a customer
payment's reference and the numbers of the invoices it paid).
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.ledger.models import Book, JournalEntry, JournalLine, JournalStatus

from ..models import BankAccount, ReconciliationLedgerItem
from .errors import ReconcileError

#: What kind of document posted a journal, by its ``source_type`` (shown on suggestions).
SOURCE_KINDS: dict[str, str] = {
    "banking.banktransaction": "bank_transaction",
    "banking.banktransfer": "transfer",
    "sales.payment": "customer_payment",
    "sales.credit_refund": "customer_refund",
    "purchases.billpayment": "bill_payment",
}


@dataclass(frozen=True)
class LedgerRef:
    entry: uuid.UUID
    line_no: int

    @classmethod
    def parse(cls, value: Any) -> LedgerRef:
        """``"<uuid>:<n>"`` or ``{"entry": uuid, "line": n}``."""
        try:
            if isinstance(value, LedgerRef):
                return value
            if isinstance(value, dict):
                return cls(uuid.UUID(str(value["entry"])), int(value["line"]))
            entry, line_no = str(value).rsplit(":", 1)
            return cls(uuid.UUID(entry), int(line_no))
        except (KeyError, TypeError, ValueError):
            raise ReconcileError(
                _("A journal line is named '<journal id>:<line number>'."),
                code="banking.reconcile.ledger_ref_invalid",
            ) from None

    def __str__(self) -> str:
        return f"{self.entry}:{self.line_no}"


@dataclass(frozen=True)
class LedgerCandidate:
    entry_id: int
    entry_public_id: uuid.UUID
    number: int | None
    line_id: int
    line_no: int
    date: dt.date
    amount: Decimal
    journal_type: str
    source_type: str
    source_id: str
    narration: str
    description: str
    contact: str = ""
    texts: tuple[str, ...] = field(default=())

    @property
    def ref(self) -> str:
        return f"{self.entry_public_id}:{self.line_no}"

    @property
    def source_kind(self) -> str:
        return SOURCE_KINDS.get(self.source_type, "journal")

    def as_dict(self) -> dict[str, Any]:
        return {
            "ref": self.ref,
            "journal": {"id": str(self.entry_public_id), "number": self.number},
            "line": self.line_no,
            "date": self.date.isoformat(),
            "amount": f"{self.amount:.2f}",
            "kind": self.source_kind,
            "source": {"type": self.source_type, "id": self.source_id},
            "contact": self.contact,
            "description": self.description or self.narration,
        }


def _texts_of_transactions(ids: Sequence[str]) -> dict[str, list[str]]:
    from ..models import BankTransaction

    rows = BankTransaction.objects.filter(public_id__in=ids).values_list("public_id", "reference")
    return {str(pk): [ref] for pk, ref in rows if ref}


def _texts_of_transfers(ids: Sequence[str]) -> dict[str, list[str]]:
    from ..models import BankTransfer

    rows = BankTransfer.objects.filter(public_id__in=ids).values_list("public_id", "reference")
    return {str(pk): [ref] for pk, ref in rows if ref}


def _texts_of_payments(ids: Sequence[str]) -> dict[str, list[str]]:
    from numo9.sales.models import CustomerPayment, PaymentAllocation

    found: dict[str, list[str]] = defaultdict(list)
    for pk, ref in CustomerPayment.objects.filter(public_id__in=ids).values_list(
        "public_id", "reference"
    ):
        if ref:
            found[str(pk)].append(ref)
    for pk, number in PaymentAllocation.objects.filter(
        payment__public_id__in=ids, reversed_at__isnull=True
    ).values_list("payment__public_id", "invoice__number"):
        if number:
            found[str(pk)].append(number)
    return dict(found)


#: ``source_type`` → (source ids → reference texts). Other apps may add theirs.
SOURCE_TEXTS: dict[str, Callable[[Sequence[str]], dict[str, list[str]]]] = {
    "banking.banktransaction": _texts_of_transactions,
    "banking.banktransfer": _texts_of_transfers,
    "sales.payment": _texts_of_payments,
}


def active_line_ids(organisation: Any) -> Any:
    """The ids of the journal lines in an active match (a values queryset)."""
    return ReconciliationLedgerItem.objects.filter(
        organisation=organisation, active=True
    ).values_list("line_id", flat=True)


def _matchable(bank: BankAccount) -> Any:
    return (
        JournalLine.objects.filter(
            account_id=bank.gl_account_id,
            book__in=(Book.BOTH, Book.ACCOUNTING),
            entry__status=JournalStatus.POSTED,
            entry__reversal_of__isnull=True,
        )
        .select_related("entry")
        .order_by("date", "entry_id", "line_no")
    )


def _candidates(rows: Iterable[JournalLine]) -> list[LedgerCandidate]:
    lines = list(rows)
    if not lines:
        return []
    entries = {line.entry_id for line in lines}
    contacts: dict[int, str] = {}
    for entry_id, name in (
        JournalLine.objects.filter(entry_id__in=entries, contact__isnull=False)
        .order_by("entry_id", "line_no")
        .values_list("entry_id", "contact__display_name")
    ):
        contacts.setdefault(entry_id, name or "")
    by_source: dict[str, set[str]] = defaultdict(set)
    for line in lines:
        if line.entry.source_type in SOURCE_TEXTS and line.entry.source_id:
            by_source[line.entry.source_type].add(line.entry.source_id)
    texts: dict[tuple[str, str], list[str]] = {}
    for source_type, ids in by_source.items():
        for source_id, found in SOURCE_TEXTS[source_type](sorted(ids)).items():
            texts[(source_type, source_id)] = found
    result = []
    for line in lines:
        entry = line.entry
        extra = texts.get((entry.source_type, entry.source_id), [])
        result.append(
            LedgerCandidate(
                entry_id=entry.pk,
                entry_public_id=entry.public_id,
                number=entry.number,
                line_id=line.id,
                line_no=line.line_no,
                date=entry.date,
                amount=(Decimal(line.debit) - Decimal(line.credit)).quantize(Decimal("0.01")),
                journal_type=entry.type,
                source_type=entry.source_type,
                source_id=entry.source_id,
                narration=entry.narration,
                description=line.description,
                contact=contacts.get(entry.pk, ""),
                texts=tuple(dict.fromkeys(t for t in (line.description, *extra) if t)),
            )
        )
    return result


def open_ledger_lines(
    bank: BankAccount,
    *,
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    amount: Decimal | None = None,
    limit: int | None = None,
) -> list[LedgerCandidate]:
    """The matchable lines of the account (module docstring), oldest first."""
    rows = _matchable(bank).exclude(id__in=active_line_ids(bank.organisation))
    if date_from is not None:
        rows = rows.filter(date__gte=date_from)
    if date_to is not None:
        rows = rows.filter(date__lte=date_to)
    if amount is not None:
        rows = rows.filter(debit=amount) if amount > 0 else rows.filter(credit=-amount)
    if limit is not None:
        rows = rows[:limit]
    return _candidates(rows)


def candidates_of_entry(bank: BankAccount, entry: JournalEntry | None) -> list[LedgerCandidate]:
    """The journal's lines on the bank account (a new payment, spend or transfer); [] without
    a journal."""
    if entry is None:
        return []
    return _candidates(_matchable(bank).filter(entry_id=entry.pk))


def resolve_ledger_refs(bank: BankAccount, refs: Iterable[Any]) -> list[LedgerCandidate]:
    """Refs → candidates, each checked (module docstring); duplicates are refused."""
    wanted = [LedgerRef.parse(ref) for ref in refs]
    if len(set(wanted)) != len(wanted):
        raise ReconcileError(
            _("The same journal line is given twice."), code="banking.reconcile.ledger_line_twice"
        )
    result = []
    taken = set(active_line_ids(bank.organisation))
    for ref in wanted:
        line = (
            JournalLine.objects.filter(
                entry__public_id=ref.entry, line_no=ref.line_no, account_id=bank.gl_account_id
            )
            .select_related("entry")
            .first()
        )
        if line is None:
            raise ReconcileError(
                _("Journal line %(ref)s isn't on %(name)s."),
                code="banking.reconcile.ledger_line_unknown",
                params={"ref": str(ref), "name": bank.display_name},
            )
        entry = line.entry
        if (
            entry.status != JournalStatus.POSTED
            or entry.reversal_of_id is not None
            or line.book not in (Book.BOTH, Book.ACCOUNTING)
        ):
            raise ReconcileError(
                _("Journal %(number)s isn't posted (or was reversed): it can't be matched."),
                code="banking.reconcile.ledger_line_not_posted",
                params={"number": entry.number or str(ref)},
            )
        if line.id in taken:
            raise ReconcileError(
                _("Journal %(number)s line %(line)d is already matched to a statement line."),
                code="banking.reconcile.ledger_line_matched",
                status=409,
                params={"number": entry.number or "—", "line": line.line_no},
            )
        result.extend(_candidates([line]))
    return result
