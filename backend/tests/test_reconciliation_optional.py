"""F-05-T15 — proof that nothing depends on reconciliation: an account with reconciliation
disabled runs every banking, report and payment flow, with 0 reconciled lines.

The account never reconciles. On it: spend / receive money (with tax) and a void, transfers and
a void, a statement import and an undo, bank rules (auto-apply, revert, review + confirm), a
customer payment with an overpayment credit and its refund. Then the reports — trial balance,
balance sheet and P&L figures, the bank register, the ledger balance, the reconciliation report
(read-only) — all run, and turning reconciliation on and off changes none of their figures."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.banking.balances import ledger_balance
from numo9.banking.models import (
    BankRuleAllocation,
    ReconciliationMatch,
    StatementLine,
    StatementLineStatus,
)
from numo9.banking.reconciliation.report import reconciliation_report
from numo9.banking.reconciliation.settings import update_reconciliation_settings
from numo9.banking.register import register
from numo9.banking.rules.apply import apply_rules, confirm_line, revert_line
from numo9.banking.statements.mappings import builtin, ensure_builtin_mappings
from numo9.banking.statements.service import commit_import, undo_import
from numo9.banking.statements.source import FileStatementSource
from numo9.banking.transactions import (
    MoneyLine,
    MoneySpec,
    TaxPortion,
    record_bank_transaction,
    void_bank_transaction,
)
from numo9.banking.transfers import record_transfer, void_transfer
from numo9.ledger.models import SystemRole
from numo9.ledger.trial_balance import trial_balance
from numo9.reports.parameters import DateRange
from numo9.reports.statements import balance_figures, pnl_figures
from numo9.sales.allocations import open_balance
from numo9.sales.models import CustomerCredit
from numo9.sales.receipts import receive_payment, refund_credit
from numo9.tenancy.context import org_context
from tests.bank_rule_helpers import rule
from tests.reconciliation_helpers import books, invoice, money
from tests.statement_helpers import batch, fixture

pytestmark = pytest.mark.django_db
D = Decimal
JUNE = DateRange(dt.date(2026, 6, 1), dt.date(2026, 6, 30))


def _figures(made: dict[str, Any]) -> dict[str, Any]:
    bank = made["bank"]
    with org_context(made["org"]):
        tb = trial_balance("accounting", dt.date(2026, 6, 30))
        sheet = balance_figures(made["org"], [dt.date(2026, 6, 30)])
        pnl = pnl_figures([JUNE])
        rows = register(bank)
        return {
            "tb": sorted((r.code, r.debit, r.credit) for r in tb.rows),
            "sheet": sorted((k, tuple(v)) for k, v in sheet.balances.items()),
            "pnl": sorted(
                (section, a.pk, tuple(v))
                for section, items in pnl.sections.items()
                for a, v in items
            ),
            "register": [(r["date"], r["received"], r["spent"]) for r in rows],
            "balance": ledger_balance(bank),
        }


def test_disabled_account_runs_every_flow(made_disabled: dict[str, Any]) -> None:
    with org_context(made_disabled["org"]):
        _every_flow(made_disabled)


def _every_flow(made: dict[str, Any]) -> None:
    org, bank, owner = made["org"], made["bank"], made["owner"]
    assert bank.is_reconciled_tracking is False

    # spend / receive money, with tax, and a void
    money(made, "receive", "5000.00", date=dt.date(2026, 6, 1))
    record_bank_transaction(
        MoneySpec(
            "spend",
            bank,
            dt.date(2026, 6, 2),
            [
                MoneyLine(
                    made["fees"],
                    D("113.00"),
                    taxes=[TaxPortion(SystemRole.ITC_RECEIVABLE, D("13.00"))],
                )
            ],
            tax_mode="inclusive",
        ),
        user=owner,
    )
    void_bank_transaction(money(made, "spend", "40.00", date=dt.date(2026, 6, 2)), user=owner)

    # transfers and a void
    record_transfer(bank, made["savings"], date=dt.date(2026, 6, 4), amount="200.00", user=owner)
    void_transfer(
        record_transfer(bank, made["savings"], date=dt.date(2026, 6, 4), amount="1.00", user=owner),
        user=owner,
    )

    # statement import, a second import undone
    with org_context(org):
        rbc = builtin(ensure_builtin_mappings(org), "rbc")
        assert rbc is not None
        imported = commit_import(
            batch(bank), FileStatementSource(fixture("rbc_chequing.csv"), "rbc.csv", rbc.layout())
        )
        assert imported.lines_new == 5
        header = fixture("rbc_chequing.csv").splitlines()[0]
        extra = header + b'\nChequing,01234-5678901,6/20/2026,,"Extra","",-1.00,\n'
        undone = commit_import(batch(bank), FileStatementSource(extra, "extra.csv", rbc.layout()))
        undo_import(undone, user=owner)

    # bank rules: auto-apply, revert, review + confirm
    with org_context(org):
        coffee = rule(
            org, "Coffee", conditions=[("description", "contains", "tim hortons")], auto_apply=True
        )
        hydro = rule(org, "Hydro", conditions=[("description", "contains", "hydro")])
        for item in (coffee, hydro):
            BankRuleAllocation.objects.create(
                organisation=org, rule=item, account=made["fees"], percent=D("100")
            )
        lines = list(StatementLine.objects.filter(bank_account=bank).order_by("date", "pk"))
    applied = apply_rules(lines, user=owner)
    assert len(applied.applied) == 3
    with org_context(org):
        tim = StatementLine.objects.filter(description__icontains="tim hortons").order_by("pk")
        hydro_line = StatementLine.objects.get(description__icontains="hydro")
    revert_line(tim[0], user=owner)
    confirm_line(hydro_line, user=owner)

    # customer payment with an overpayment, then the credit refunded
    owed = invoice(made, "100.00")  # 113.00
    with org_context(org):
        customer = made["customers"]["ON"]
    receive_payment(customer, bank, dt.date(2026, 6, 20), D("133.00"), owner)
    with org_context(org):
        owed.refresh_from_db()
        assert open_balance(owed) == D("0.00")
        credit = CustomerCredit.objects.get()
    refund_credit(credit, bank, dt.date(2026, 6, 21), D("20.00"), owner)

    # reports run; reconciliation state is untouched
    before = _figures(made)
    with org_context(org):
        tb = trial_balance("accounting", dt.date(2026, 6, 30))
        assert sum(r.debit for r in tb.rows) == sum(r.credit for r in tb.rows)
    coded = D("4.25") + D("132.48")  # one coffee (the other reverted) and Hydro, coded by rules
    paid = D("133.00") - D("20.00")  # the customer payment less the refunded credit
    assert before["balance"] == D("5000.00") - D("113.00") - D("200.00") - coded + paid
    report = reconciliation_report(bank, as_of=dt.date(2026, 6, 30))
    assert report.enabled is False and report.reconciled_count == 0
    with org_context(org):
        assert ReconciliationMatch.objects.count() == 0
        assert not StatementLine.objects.filter(reconciled=True).exists()
        assert not StatementLine.objects.filter(status=StatementLineStatus.MATCHED).exists()

    # turning reconciliation on and off changes no figure
    update_reconciliation_settings(
        bank, enabled=True, opening_balance="10.00", opening_date=dt.date(2026, 5, 31)
    )
    assert _figures(made) == before
    update_reconciliation_settings(bank, enabled=False)
    assert _figures(made) == before


@pytest.fixture
def made_disabled() -> dict[str, Any]:
    made = books()
    update_reconciliation_settings(made["bank"], enabled=False)
    with org_context(made["org"]):
        made["bank"].refresh_from_db()
    return made
