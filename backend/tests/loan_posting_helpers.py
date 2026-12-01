"""Shared fixtures of the FN-03 loan posting tests: the reference car loan (35,000.00 at 6.99 %
for 60 monthly payments from 1 Dec 2026 → 692.88), disbursed, active and with its schedule."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from numo9.finance.disbursement import disburse
from numo9.finance.models import Loan, LoanScheduleLine
from numo9.finance.schedules import ensure_schedule
from numo9.finance.status import activate
from numo9.ledger.balances import balances
from numo9.ledger.models import JournalEntry, JournalLine
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.finance_helpers import car_loan


def active_car_loan(org: Organisation, **fields: Any) -> Loan:
    """The car loan, disbursed (Dr 1010 / Cr its loan account 35,000.00), active, schedule v1."""
    loan = car_loan(org, **fields)
    disburse(loan, not_duplicate=True)
    loan.refresh_from_db()
    activate(loan)
    loan.refresh_from_db()
    ensure_schedule(loan)
    return loan


def line(loan: Loan, n: int) -> LoanScheduleLine:
    with org_context(loan.organisation):
        found: LoanScheduleLine = LoanScheduleLine.objects.select_related("version").get(
            organisation=loan.organisation, version__loan=loan, version__active=True, n=n
        )
        return found


def ledger_balance(org: Organisation, account_id: int | None) -> Decimal:
    """The account's balance (debit − credit) in the accounting book."""
    key = int(account_id or 0)
    with org_context(org):
        found: Decimal = balances("accounting", accounts=[key]).get(key, Decimal("0.00"))
        return found


def owed(loan: Loan) -> Decimal:
    """What the ledger says is owed on the loan (credit balance of a borrowed loan's account)."""
    return -ledger_balance(loan.organisation, loan.loan_account_id)


def entry_lines(entry: JournalEntry) -> list[tuple[str, Decimal, Decimal]]:
    with org_context(entry.organisation):
        return [
            (code, Decimal(debit), Decimal(credit))
            for code, debit, credit in JournalLine.objects.filter(entry=entry)
            .order_by("line_no")
            .values_list("account__code", "debit", "credit")
        ]


def loan_entries(loan: Loan, kind: str = "loan_payment") -> list[JournalEntry]:
    with org_context(loan.organisation):
        return list(
            JournalEntry.objects.filter(
                source_type="finance.loan", source_id=str(loan.public_id), type=kind
            ).order_by("date", "number")
        )


def chequing(org: Organisation) -> Any:
    """The template's 1010 Chequing as a reconciled bank account (F-01, F-05)."""
    from numo9.banking.models import BankAccount
    from numo9.banking.services import attach_bank_account
    from tests.finance_helpers import account

    with org_context(org):
        found = BankAccount.objects.filter(gl_account__code="1010").first()
        if found is not None:
            return found
    bank = attach_bank_account(account(org, "1010"), type="chequing", display_name="RBC Chequing")
    with org_context(org):
        bank.is_reconciled_tracking = True
        bank.save()
    return bank


def import_lines(org: Organisation, bank: Any, rows: list[tuple[str, str, str]]) -> list[Any]:
    """Import a generic CSV statement (date, description, amount) into ``bank`` through the F-02
    commit service; the new statement lines, oldest first."""
    from numo9.banking.models import StatementImport, StatementLine
    from numo9.banking.statements.mappings import builtin, ensure_builtin_mappings
    from numo9.banking.statements.service import commit_import
    from numo9.banking.statements.source import FileStatementSource

    body = "Date,Description,Amount\n" + "".join(
        f"{d},{text},{amount}\n" for d, text, amount in rows
    )
    with org_context(org):
        generic = builtin(ensure_builtin_mappings(org), "generic")
        assert generic is not None
        batch = StatementImport.objects.create(
            organisation=org, bank_account=bank, file_name="rbc.csv"
        )
        commit_import(batch, FileStatementSource(body.encode(), "rbc.csv", generic.layout()))
        return list(StatementLine.objects.filter(statement_import=batch).order_by("date", "pk"))
