"""F-05-T07 — split: one statement line into a matched portion plus a new spend / receive line.

Acceptance (integration): a 1,000 deposit = 990 invoice + 10 fee line; the GL is balanced. Also
the netted bank fee (990 deposit for a 1,000 invoice payment: a 10.00 spend to Bank fees), a
split against an existing transaction, and the refusals (nothing left, no target)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.banking.models import BankTransactionKind, StatementLine
from numo9.banking.reconciliation.split import Remainder, split_line
from numo9.ledger.models import JournalLine
from numo9.sales.allocations import open_balance
from numo9.sales.models import CustomerPayment
from numo9.tenancy.context import org_context
from tests.reconciliation_helpers import books, invoice, ledger_ref, line, money, refused

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def made() -> dict[str, Any]:
    return books()


def _gl(made: dict[str, Any]) -> tuple[D, D, D]:
    """Total debits, total credits, and the bank account's movement."""
    with org_context(made["org"]):
        rows = list(JournalLine.objects.all())
        bank = made["bank"].gl_account_id
        return (
            sum((r.debit for r in rows), D("0")),
            sum((r.credit for r in rows), D("0")),
            sum((r.debit - r.credit for r in rows if r.account_id == bank), D("0")),
        )


def test_1000_deposit_is_990_invoice_plus_10_line(made: dict[str, Any]) -> None:
    owed = invoice(made, "1000.00")  # 1,130.00
    deposit = line(made, "1000.00", "DEPOSIT", reference="DEP-1")
    before = _gl(made)
    result = split_line(
        deposit,
        remainder=Remainder(made["income"], description="Rounding received"),
        invoices=[(owed, D("990.00"))],
        user=made["owner"],
    )
    assert result.match.source == "split" and result.match.kind == "one_to_many"
    assert (result.transaction.kind, result.transaction.total) == (
        BankTransactionKind.RECEIVE,
        D("10.00"),
    )
    debit, credit, moved = _gl(made)
    assert debit == credit
    assert moved - before[2] == D("1000.00")
    with org_context(made["org"]):
        owed.refresh_from_db()
        assert open_balance(owed) == D("140.00")
        assert CustomerPayment.objects.get().amount == D("990.00")
        assert StatementLine.objects.get(pk=deposit.pk).reconciled
        assert sorted(i.amount for i in result.match.ledger_items.all()) == [
            D("10.00"),
            D("990.00"),
        ]


def test_bank_fee_netted_from_a_deposit(made: dict[str, Any]) -> None:
    owed = invoice(made, "1000.00")  # 1,130.00
    deposit = line(made, "1120.00", "DEPOSIT NET OF FEE")
    result = split_line(
        deposit,
        remainder=Remainder(made["fees"], description="Deposit fee"),
        invoices=[(owed, D("1130.00"))],
        user=made["owner"],
    )
    assert (result.transaction.kind, result.transaction.total) == (
        BankTransactionKind.SPEND,
        D("10.00"),
    )
    debit, credit, moved = _gl(made)
    assert debit == credit and moved == D("1120.00")
    with org_context(made["org"]):
        owed.refresh_from_db()
        assert open_balance(owed) == D("0.00")


def test_split_against_an_existing_transaction_and_refusals(made: dict[str, Any]) -> None:
    received = money(made, "receive", "500.00")
    stmt = line(made, "495.00", "WIRE IN")
    with refused("banking.reconcile.split_target_required"):
        split_line(stmt, remainder=Remainder(made["fees"]), user=made["owner"])
    exact = money(made, "receive", "495.00")
    with refused("banking.reconcile.split_nothing_left"):
        split_line(
            stmt,
            remainder=Remainder(made["fees"]),
            ledger_refs=[ledger_ref(made, exact)],
            user=made["owner"],
        )
    result = split_line(
        stmt,
        remainder=Remainder(made["fees"], description="Wire fee"),
        ledger_refs=[ledger_ref(made, received)],
        user=made["owner"],
    )
    assert result.transaction.total == D("5.00") and result.match.total == D("495.00")
