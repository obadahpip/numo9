"""Shared books for the reconciliation tests (F-05): an Ontario organisation with the template
chart, people, two bank accounts (chequing, savings), an income and an expense account, ON
customers and helpers to post spend / receive money and to write statement lines."""

from __future__ import annotations

import contextlib
import datetime as dt
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest

from numo9.banking.models import BankAccount, BankTransaction, CashControlPolicy, StatementLine
from numo9.banking.services import create_bank_account
from numo9.banking.transactions import MoneyLine, MoneySpec, record_bank_transaction
from numo9.ledger.models import Account, JournalLine
from numo9.tenancy.context import org_context
from tests.bank_rule_helpers import statement_line
from tests.journal_helpers import people
from tests.ledger_helpers import account
from tests.sales_helpers import sales_books

__all__ = [
    "DAY",
    "bank_line",
    "books",
    "invoice",
    "ledger_ref",
    "line",
    "money",
    "refused",
    "statement_line",
]

DAY = dt.date(2026, 6, 15)


def books(name: str = "Refined Interiors Inc.") -> dict[str, Any]:
    made = sales_books(name)
    org = made["org"]
    made.update(people(org))
    made["bank"] = create_bank_account(org, type="chequing", display_name="TD Chequing")
    made["savings"] = create_bank_account(org, type="savings", display_name="TD Savings")
    with org_context(org):
        made["fees"] = account(org, "5905", "Bank fees")
        made["income"] = Account.objects.filter(subtype="revenue").order_by("code").first()
        made["bank"].is_reconciled_tracking = True
        made["bank"].save()
        made["savings"].is_reconciled_tracking = True
        made["savings"].save()
        # Overdrafts allowed: the tests post spends before or without deposits.
        CashControlPolicy.objects.filter(account_type__in=["chequing", "savings"]).update(
            standard_action="allow", adviser_action="allow"
        )
    return made


def money(
    made: dict[str, Any],
    kind: str,
    amount: str,
    *,
    bank: BankAccount | None = None,
    date: dt.date = DAY,
    contact: Any = None,
    reference: str = "",
) -> BankTransaction:
    """A posted spend (to Bank fees) or receive (from income), no tax."""
    target = made["fees"] if kind == "spend" else made["income"]
    return record_bank_transaction(
        MoneySpec(
            kind,
            bank or made["bank"],
            date,
            [MoneyLine(target, Decimal(amount))],
            contact=contact,
            reference=reference,
            tax_mode="no_tax",
        ),
        user=made["owner"],
    )


def bank_line(entry: Any, bank: BankAccount) -> JournalLine:
    """The journal line of ``entry`` on the bank account's ledger account."""
    with org_context(bank.organisation):
        line: JournalLine = JournalLine.objects.get(entry=entry, account=bank.gl_account)
        return line


def line(made: dict[str, Any], amount: str, description: str = "", **fields: Any) -> StatementLine:
    bank = fields.pop("bank", made["bank"])
    with org_context(made["org"]):
        return statement_line(made["org"], bank, amount, description, **fields)


def invoice(made: dict[str, Any], price: str, due: dt.date = DAY, **fields: Any) -> Any:
    """An approved invoice of ``price`` + 13 % HST (100.00 → 113.00) for the ON customer."""
    from numo9.sales.posting import approve
    from tests.sales_helpers import draft

    drafted = draft(made, [("1", price, "sales.ON.standard")], **fields)
    with org_context(made["org"]):
        drafted.due_date = due
        drafted.save(update_fields=["due_date"])
    return approve(drafted, made["owner"])


def ledger_ref(made: dict[str, Any], txn: Any, bank: BankAccount | None = None) -> str:
    """``"<journal id>:<line no>"`` of the transaction's (payment's, transfer's) bank line."""
    found = bank_line(txn.journal_entry, bank or made["bank"])
    return f"{txn.journal_entry.public_id}:{found.line_no}"


@contextlib.contextmanager
def refused(code: str, status: int | None = None) -> Iterator[None]:
    """Expect a ``ReconcileError`` with this code (and HTTP status)."""
    from numo9.banking.reconciliation.errors import ReconcileError

    with pytest.raises(ReconcileError) as info:
        yield
    assert info.value.code == code, info.value
    if status is not None:
        assert info.value.status == status
