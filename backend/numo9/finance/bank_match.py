"""Bank-match matcher (FN-03-T07): "Looks like a payment on Vehicle loan — RBC (#14 of 60)".

A bank line — an imported **statement line** (F-02: uncoded, or coded by a bank rule as a draft
still waiting for review; not matched or ignored) or a **spend / receive money** transaction (F-01,
draft or posted, not voided, not a statement line's coding) — is compared with the
unposted payments of the organisation's active loans:

- **direction** — money out for a borrowed loan, money in for a lent one;
- **bank account** — the loan's bank account is the line's (a loan without one matches any);
- **amount** within the tolerance — ``TOLERANCE_PERCENT`` (10 %) of the scheduled payment, at
  least ``MIN_TOLERANCE`` (1.00): an extra payment or a fee on top is still recognised (FN-03-T08
  splits the difference); outside it, never suggested;
- **date** within the window — the bank account's reconciliation window (7 days by default) of
  the payment date.

**Score** (0–100, the F-05 suggestion parts, ``reasons``): amount 40 when equal to the cent, else
scaled down to 10 at the tolerance's edge; date ≤ 30 (``date_points``); payee ≤ 15 — the line's
payee or description against the lender (``contact_points``); reference 15 — the loan's reference
or its last group of digits ("0418" of VL-2026-0418) in the line's text (``reference_points``).

``suggest(bank_line)`` → the best ``LoanSuggestion``s for a line (highest score first; nothing is
posted until someone confirms, FN-03-T08); ``loan_suggestions(loan)`` → the open bank lines that
look like its unposted payments (the loan's Postings tab). Each suggestion carries the payment
(number of the count), the difference (bank − payment) and the **split preview**: the journal
lines the confirmation posts when the amounts agree.

Lines already used by a loan posting are never suggested again.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

from django.db.models import Q

from numo9.tenancy.context import org_context

from .models import (
    Loan,
    LoanPosting,
    LoanScheduleLine,
    LoanStatus,
    ScheduleLineStatus,
)
from .overdue import expected_amount, late_fee_of

ZERO = Decimal("0.00")
TOLERANCE_PERCENT = Decimal("10")
MIN_TOLERANCE = Decimal("1.00")
DEFAULT_WINDOW = 7
AMOUNT_POINTS = 40
MIN_AMOUNT_POINTS = 10
STATEMENT_LINE = "statement_line"
BANK_TRANSACTION = "bank_transaction"


@dataclass(frozen=True)
class BankLine:
    """What the matcher reads from a statement line or a spend / receive."""

    kind: str  # STATEMENT_LINE | BANK_TRANSACTION
    obj: Any
    bank_account: Any  # banking.BankAccount
    date: dt.date
    amount: Decimal  # always positive
    money_in: bool
    payee: str = ""
    description: str = ""
    reference: str = ""

    @property
    def id(self) -> str:
        return str(self.obj.public_id)

    @property
    def window(self) -> int:
        return int(getattr(self.bank_account, "reconciliation_date_window", 0) or DEFAULT_WINDOW)

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "id": self.id,
            "bank_account": str(self.bank_account.public_id),
            "date": self.date.isoformat(),
            "amount": f"{self.amount:.2f}",
            "direction": "in" if self.money_in else "out",
            "payee": self.payee,
            "description": self.description,
            "reference": self.reference,
        }


def from_statement_line(line: Any) -> BankLine:
    amount = Decimal(line.amount)
    return BankLine(
        STATEMENT_LINE,
        line,
        line.bank_account,
        line.date,
        abs(amount),
        amount > 0,
        line.payee,
        line.description,
        line.reference,
    )


def from_bank_transaction(txn: Any) -> BankLine:
    from numo9.banking.models import BankTransactionKind

    with org_context(txn.organisation):
        texts = [line.description for line in txn.lines.all() if line.description]
        payee = txn.contact.display_name if txn.contact is not None else ""
    return BankLine(
        BANK_TRANSACTION,
        txn,
        txn.bank_account,
        txn.date,
        Decimal(txn.total),
        txn.kind == BankTransactionKind.RECEIVE,
        payee,
        " ".join(texts),
        txn.reference,
    )


@dataclass(frozen=True)
class LoanSuggestion:
    loan: Loan
    line: LoanScheduleLine
    count: int
    bank_line: BankLine
    score: int
    days: int
    reasons: dict[str, int] = field(default_factory=dict)

    late_fee: Decimal = ZERO

    @property
    def difference(self) -> Decimal:
        """What the bank line paid above (+) or below (−) the scheduled payment (plus the late fee
        of an overdue payment, FN-03-T09)."""
        return self.bank_line.amount - self.line.payment - self.late_fee

    def preview(self) -> list[dict[str, Any]]:
        """The journal lines confirming would post when the amounts agree (the scheduled split)."""
        from .posting import Split, journal_lines

        split = Split(
            principal=self.line.principal - self.line.extra,
            interest=self.line.interest,
            extra=self.line.extra,
            fee=self.late_fee,
        )
        bank = self.bank_line.bank_account.gl_account
        rows = journal_lines(self.loan, split, bank, "")
        return [
            {
                "account": {
                    "id": str(spec.account.public_id),
                    "code": spec.account.code,
                    "name": str(spec.account),
                },
                "debit": f"{spec.debit:.2f}",
                "credit": f"{spec.credit:.2f}",
            }
            for spec in rows
        ]

    def as_dict(self) -> dict[str, Any]:
        loan = self.loan
        return {
            "loan": {
                "id": str(loan.public_id),
                "label": loan.label,
                "reference": loan.reference,
                "direction": loan.direction,
            },
            "payment": {
                "n": self.line.n,
                "count": self.count,
                "date": self.line.date.isoformat(),
                "payment": f"{self.line.payment:.2f}",
                "interest": f"{self.line.interest:.2f}",
                "principal": f"{self.line.principal:.2f}",
                "closing": f"{self.line.closing:.2f}",
                "status": self.line.status,
                "late_fee": f"{self.late_fee:.2f}",
            },
            "bank_line": self.bank_line.as_dict(),
            "score": self.score,
            "days": self.days,
            "reasons": self.reasons,
            "difference": f"{self.difference:.2f}",
            "preview": self.preview(),
        }


def tolerance(payment: Decimal) -> Decimal:
    return max(MIN_TOLERANCE, (payment * TOLERANCE_PERCENT / 100).quantize(Decimal("0.01")))


def amount_points(bank: Decimal, payment: Decimal) -> int:
    """40 when equal to the cent, down to 10 at the tolerance's edge; -1 outside it."""
    gap = abs(bank - payment)
    if gap == 0:
        return AMOUNT_POINTS
    edge = tolerance(payment)
    if gap > edge:
        return -1
    scaled = (AMOUNT_POINTS - 5) - (AMOUNT_POINTS - 5 - MIN_AMOUNT_POINTS) * gap / edge
    return max(MIN_AMOUNT_POINTS, int(scaled))


def reference_texts(loan: Loan) -> list[str]:
    """The loan's reference and its last group of digits (≥ 3 of them)."""
    texts = [loan.reference] if loan.reference else []
    groups = re.findall(r"\d{3,}", loan.reference or "")
    if groups:
        texts.append(groups[-1])
    return texts


def _points(bank_line: BankLine, loan: Loan, days: int) -> dict[str, int]:
    from numo9.banking.reconciliation.suggestions import (
        contact_points,
        date_points,
        reference_points,
    )

    said = SimpleNamespace(
        payee=bank_line.payee, description=bank_line.description, reference=bank_line.reference
    )
    lender = loan.contact.display_name if loan.contact is not None else ""
    return {
        "date": date_points(days, bank_line.window),
        "contact": contact_points(said, lender) if lender else 0,  # type: ignore[arg-type]
        "reference": reference_points(said, reference_texts(loan)),  # type: ignore[arg-type]
    }


def _unposted(loan: Loan, start: dt.date, end: dt.date) -> list[LoanScheduleLine]:
    return list(
        LoanScheduleLine.objects.filter(
            organisation=loan.organisation,
            version__loan=loan,
            version__active=True,
            status=ScheduleLineStatus.SCHEDULED,
            date__gte=start,
            date__lte=end,
        )
        .select_related("version")
        .order_by("n")
    )


def _count(line: LoanScheduleLine) -> int:
    return int(
        LoanScheduleLine.objects.filter(
            organisation=line.organisation, version_id=line.version_id
        ).count()
    )


def candidates(bank_line: BankLine, loan: Loan) -> list[LoanSuggestion]:
    """The loan's unposted payments ``bank_line`` may be (module docstring)."""
    if loan.is_borrowed == bank_line.money_in:
        return []
    gl = getattr(bank_line.bank_account, "gl_account_id", None)
    if loan.bank_account_id is not None and loan.bank_account_id != gl:
        return []
    window = dt.timedelta(days=bank_line.window)
    found = []
    for row in _unposted(loan, bank_line.date - window, bank_line.date + window):
        points = amount_points(bank_line.amount, expected_amount(loan, row))
        if points < 0:
            continue
        days = abs((bank_line.date - row.date).days)
        reasons = {"amount": points, **_points(bank_line, loan, days)}
        found.append(
            LoanSuggestion(
                loan=loan,
                line=row,
                count=_count(row),
                bank_line=bank_line,
                score=min(100, sum(reasons.values())),
                days=days,
                reasons=reasons,
                late_fee=late_fee_of(loan, row.n),
            )
        )
    return found


def _order(item: LoanSuggestion) -> tuple[Any, ...]:
    return (-item.score, item.days, item.line.date, item.loan.pk, item.line.n)


def used(bank_line: BankLine) -> bool:
    """The line is already a loan posting's bank line."""
    if bank_line.kind == STATEMENT_LINE:
        return LoanPosting.objects.filter(
            statement_line=bank_line.obj, deleted_at__isnull=True
        ).exists()
    return LoanPosting.objects.filter(
        bank_transaction=bank_line.obj, deleted_at__isnull=True
    ).exists()


def open_line(bank_line: BankLine) -> bool:
    """A line that may still become a loan payment (module docstring)."""
    from numo9.banking.models import BankTransactionStatus, StatementLineStatus

    obj = bank_line.obj
    if bank_line.kind == STATEMENT_LINE:
        if obj.reconciled or obj.status not in (
            StatementLineStatus.UNCODED,
            StatementLineStatus.CODED,
        ):
            return False
        txn = obj.bank_transaction
        if obj.status == StatementLineStatus.CODED and (
            txn is None or txn.status != BankTransactionStatus.DRAFT
        ):
            return False  # coded and posted: its own journal is the payment
    elif obj.status == BankTransactionStatus.VOIDED:
        return False
    return not used(bank_line)


def suggest(bank_line: BankLine, *, limit: int = 3) -> list[LoanSuggestion]:
    """The best loan-payment suggestions for ``bank_line`` (module docstring)."""
    organisation = bank_line.obj.organisation
    with org_context(organisation):
        if not open_line(bank_line):
            return []
        loans = Loan.objects.filter(status=LoanStatus.ACTIVE, is_revolving=False).select_related(
            "contact"
        )
        found = [s for loan in loans for s in candidates(bank_line, loan)]
        return sorted(found, key=_order)[:limit]


def _statement_lines(loan: Loan, start: dt.date, end: dt.date) -> list[Any]:
    from numo9.banking.models import StatementLine, StatementLineStatus

    lines = StatementLine.objects.filter(
        status__in=(StatementLineStatus.UNCODED, StatementLineStatus.CODED),
        reconciled=False,
        date__gte=start,
        date__lte=end,
    ).select_related("bank_account", "bank_transaction")
    lines = lines.filter(amount__gt=0) if not loan.is_borrowed else lines.filter(amount__lt=0)
    if loan.bank_account_id is not None:
        lines = lines.filter(bank_account__gl_account_id=loan.bank_account_id)
    return list(lines.order_by("date", "pk"))


def _transactions(loan: Loan, start: dt.date, end: dt.date) -> list[Any]:
    from numo9.banking.models import BankTransaction, BankTransactionKind, BankTransactionStatus

    kind = BankTransactionKind.SPEND if loan.is_borrowed else BankTransactionKind.RECEIVE
    txns = (
        BankTransaction.objects.filter(kind=kind, date__gte=start, date__lte=end)
        .exclude(status=BankTransactionStatus.VOIDED)
        .exclude(Q(statement_lines__isnull=False))
        .select_related("bank_account", "contact")
        .prefetch_related("lines")
    )
    if loan.bank_account_id is not None:
        txns = txns.filter(bank_account__gl_account_id=loan.bank_account_id)
    return list(txns.order_by("date", "pk"))


def loan_suggestions(loan: Loan, *, today: dt.date | None = None) -> list[LoanSuggestion]:
    """Open bank lines that look like ``loan``'s unposted payments due up to ``today`` + the
    window: per bank line its best payment, best first."""
    from django.utils import timezone

    today = today or timezone.localdate()
    with org_context(loan.organisation):
        due = LoanScheduleLine.objects.filter(
            organisation=loan.organisation,
            version__loan=loan,
            version__active=True,
            status=ScheduleLineStatus.SCHEDULED,
            date__lte=today + dt.timedelta(days=31),
        ).order_by("date")
        first = due.first()
        if loan.status != LoanStatus.ACTIVE or first is None:
            return []
        start = first.date - dt.timedelta(days=31)
        end = today + dt.timedelta(days=31)
        lines = [from_statement_line(s) for s in _statement_lines(loan, start, end)]
        lines += [from_bank_transaction(t) for t in _transactions(loan, start, end)]
        best: list[LoanSuggestion] = []
        for bank_line in lines:
            if not open_line(bank_line):
                continue
            found = sorted(candidates(bank_line, loan), key=_order)
            if found:
                best.append(found[0])
        return sorted(best, key=_order)


__all__ = [
    "BankLine",
    "LoanSuggestion",
    "candidates",
    "from_bank_transaction",
    "from_statement_line",
    "loan_suggestions",
    "suggest",
]
