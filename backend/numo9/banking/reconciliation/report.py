"""The reconciliation report (F-05-T10): where an account's reconciliation stands on a date.

``reconciliation_report(bank, as_of=None)`` — ``as_of`` defaults to the account's statement
balance date, else today. The period is (opening date, ``as_of``]: what is dated on or before the
opening reconciled balance's date (settings, F-05-T03) is covered by that balance.

- ``statement_balance`` — the bank's balance: the account's ``statement_balance`` when it is
  dated ``as_of`` (``statement_balance_source`` = ``statement``: from the last import, F-02-T14,
  or typed in); otherwise the opening balance + every statement line of the period that isn't
  ignored (``lines``);
- ``reconciled_balance`` — the opening reconciled balance + the matched journal lines of the
  active matches dated in the period (the business rule of F-05);
- ``difference`` = statement balance − reconciled balance: 0.00 once every line of the
  statement is matched;
- ``unreconciled_lines`` — statement lines of the period not reconciled (and not ignored), with
  their total;
- ``unpresented`` — ledger lines of the period on the bank account that no active match of the
  period holds: cheques written but not cashed, deposits in transit. A journal and its reversal
  that are both unmatched net to zero and are left out;
- ``ledger_balance`` — the account's general-ledger balance on ``as_of`` (every posted line),
  for reference;
- ``progress`` — reconciled lines of the period / all of them ("38 of 52").

Reading only: the report changes nothing and works whether reconciliation is enabled or not.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db.models import Sum
from django.utils import timezone

from numo9.ledger.models import Book, JournalLine, JournalStatus
from numo9.tenancy.context import org_context

from ..models import (
    BankAccount,
    ReconciliationLedgerItem,
    StatementLine,
    StatementLineStatus,
)
from .ledger import LedgerCandidate, _candidates
from .settings import reconciliation_settings

ZERO = Decimal("0.00")


def _money(value: Any) -> str:
    return f"{Decimal(value or 0):.2f}"


@dataclass
class ReconciliationReport:
    bank: BankAccount
    as_of: dt.date
    enabled: bool
    opening_balance: Decimal
    opening_date: dt.date | None
    statement_balance: Decimal
    statement_balance_source: str
    reconciled_balance: Decimal
    ledger_balance: Decimal
    unreconciled_lines: list[StatementLine] = field(default_factory=list)
    unpresented: list[LedgerCandidate] = field(default_factory=list)
    line_count: int = 0
    reconciled_count: int = 0

    @property
    def difference(self) -> Decimal:
        return self.statement_balance - self.reconciled_balance

    @property
    def unreconciled_total(self) -> Decimal:
        return sum((Decimal(line.amount) for line in self.unreconciled_lines), ZERO)

    @property
    def unpresented_total(self) -> Decimal:
        return sum((c.amount for c in self.unpresented), ZERO)

    def as_dict(self) -> dict[str, Any]:
        return {
            "bank_account": {"id": str(self.bank.public_id), "name": self.bank.display_name},
            "as_of": self.as_of.isoformat(),
            "enabled": self.enabled,
            "opening_balance": _money(self.opening_balance),
            "opening_date": self.opening_date.isoformat() if self.opening_date else None,
            "statement_balance": _money(self.statement_balance),
            "statement_balance_source": self.statement_balance_source,
            "reconciled_balance": _money(self.reconciled_balance),
            "difference": _money(self.difference),
            "ledger_balance": _money(self.ledger_balance),
            "progress": {"reconciled": self.reconciled_count, "total": self.line_count},
            "unreconciled_lines": {
                "count": len(self.unreconciled_lines),
                "total": _money(self.unreconciled_total),
                "results": [statement_line_row(line) for line in self.unreconciled_lines],
            },
            "unpresented": {
                "count": len(self.unpresented),
                "total": _money(self.unpresented_total),
                "results": [c.as_dict() for c in self.unpresented],
            },
        }


def statement_line_row(line: StatementLine) -> dict[str, Any]:
    return {
        "id": str(line.public_id),
        "date": line.date.isoformat(),
        "amount": _money(line.amount),
        "description": line.description,
        "payee": line.payee,
        "reference": line.reference,
        "status": line.status,
        "reconciled": line.reconciled,
    }


def _default_as_of(bank: BankAccount) -> dt.date:
    if bank.statement_balance_date is not None:
        return bank.statement_balance_date
    from numo9.orgsettings.locks import local_date

    return local_date(bank.organisation, timezone.now())


def _unpresented(bank: BankAccount, start: dt.date | None, as_of: dt.date) -> list[Any]:
    matched = ReconciliationLedgerItem.objects.filter(
        organisation=bank.organisation, active=True, match__date__lte=as_of
    ).values_list("line_id", flat=True)
    rows = (
        JournalLine.objects.filter(
            account_id=bank.gl_account_id,
            book__in=(Book.BOTH, Book.ACCOUNTING),
            entry__status__in=(JournalStatus.POSTED, JournalStatus.REVERSED),
            date__lte=as_of,
        )
        .exclude(id__in=matched)
        .select_related("entry")
        .order_by("date", "entry_id", "line_no")
    )
    if start is not None:
        rows = rows.filter(date__gt=start)
    lines = list(rows)
    entries = {line.entry_id for line in lines}
    pairs = {
        line.entry_id
        for line in lines
        if line.entry.reversal_of_id is not None and line.entry.reversal_of_id in entries
    }
    pairs |= {line.entry.reversal_of_id for line in lines if line.entry_id in pairs}
    return [line for line in lines if line.entry_id not in pairs]


def reconciliation_report(bank: BankAccount, as_of: dt.date | None = None) -> ReconciliationReport:
    """The report (module docstring)."""
    with org_context(bank.organisation):
        settings = reconciliation_settings(bank)
        day = as_of or _default_as_of(bank)
        start = settings.opening_date
        lines = StatementLine.objects.filter(bank_account=bank, date__lte=day).exclude(
            status=StatementLineStatus.IGNORED
        )
        if start is not None:
            lines = lines.filter(date__gt=start)
        all_lines = list(lines.order_by("date", "pk"))
        if bank.statement_balance is not None and bank.statement_balance_date == day:
            statement, source = Decimal(bank.statement_balance), "statement"
        else:
            statement = settings.opening_balance + sum(
                (Decimal(line.amount) for line in all_lines), ZERO
            )
            source = "lines"
        items = ReconciliationLedgerItem.objects.filter(
            match__bank_account=bank, active=True, match__date__lte=day
        )
        if start is not None:
            items = items.filter(match__date__gt=start)
        matched = Decimal(items.aggregate(total=Sum("amount"))["total"] or 0)
        ledger = JournalLine.objects.filter(
            account_id=bank.gl_account_id,
            book__in=(Book.BOTH, Book.ACCOUNTING),
            entry__status__in=(JournalStatus.POSTED, JournalStatus.REVERSED),
            date__lte=day,
        ).aggregate(debit=Sum("debit"), credit=Sum("credit"))
        return ReconciliationReport(
            bank=bank,
            as_of=day,
            enabled=settings.enabled,
            opening_balance=settings.opening_balance,
            opening_date=start,
            statement_balance=statement.quantize(Decimal("0.01")),
            statement_balance_source=source,
            reconciled_balance=(settings.opening_balance + matched).quantize(Decimal("0.01")),
            ledger_balance=(
                Decimal(ledger["debit"] or 0) - Decimal(ledger["credit"] or 0)
            ).quantize(Decimal("0.01")),
            unreconciled_lines=[line for line in all_lines if not line.reconciled],
            unpresented=_candidates(_unpresented(bank, start, day)),
            line_count=len(all_lines),
            reconciled_count=sum(1 for line in all_lines if line.reconciled),
        )
