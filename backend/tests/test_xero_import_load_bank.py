"""T-01-T41 — loaders: bank accounts (F-01 types) and bank transactions from the account
transactions export (spend / receive / transfer), de-duplicated against journals and documents
already imported: no double counting — bank balance per account = the Xero TB, every month-end;
property over random spends and receipts."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.banking.models import BankAccount, BankTransaction, BankTransfer
from numo9.ledger.models import Account, JournalLine
from numo9.tenancy.context import org_context
from tests.xero_dataset import Dataset, sample
from tests.xero_import_helpers import decided_batch, import_org, run_loaders

pytestmark = pytest.mark.django_db


def gl_balance(code: str, day: dt.date) -> Decimal:
    account = Account.objects.get(code=code)
    lines = JournalLine.objects.filter(
        account=account, entry__date__lte=day, entry__status="posted"
    )
    return sum((ln.debit - ln.credit for ln in lines), Decimal(0))


def test_bank_accounts_lines_and_balances_equal_xero() -> None:
    data = sample()
    org = import_org()
    batch = decided_batch(org, data.files(month_end_tbs=False))
    reports = run_loaders(batch)
    for name, report in reports.items():
        assert report.counts["reject"] == 0, (name, report.rejects)
    lines = reports["bank_lines"]
    assert lines.counts["create"] == 3  # the spend, the receipt and the transfer
    assert int(lines.totals["already_imported"]) >= 3  # payments and the journal: not twice
    with org_context(org):
        types = {b.gl_account.code: b.type for b in BankAccount.objects.all()}
        assert types == {"1010": "chequing", "1020": "savings"}
        assert BankTransaction.objects.count() == 2 and BankTransfer.objects.count() == 1
        # The opening journal is dated the conversion date (Xero's balance the day before is
        # Numo9's opening); every month-end after it is compared as it is.
        opening = data.month_ends()[0] + dt.timedelta(days=1)
        assert gl_balance("1020", opening) == Decimal(0)
        for day in data.month_ends()[1:]:
            for code in ("1010", "1020"):
                assert gl_balance(code, day) == data.balances(day).get(code, Decimal(0)), (
                    code,
                    day,
                )
    again = run_loaders(batch, "bank_lines")["bank_lines"]
    assert (again.counts["create"], again.counts["skip"]) == (0, 3)


def test_line_already_in_the_ledger_is_a_duplicate() -> None:
    from numo9.banking.transactions import MoneyLine, MoneySpec, record_bank_transaction

    data = Dataset()
    supplier = data.contact("Paper Co", "supplier")
    data.balance("1010", "500.00")
    data.close_opening()
    data.spend(dt.date(2026, 7, 7), supplier, "6300", "25.00", "FEE-7")
    org = import_org()
    batch = decided_batch(org, data.files(month_end_tbs=False))
    run_loaders(
        batch, "chart_of_accounts", "bank_accounts", "contacts", "opening_balances", "opening_post"
    )
    with org_context(org):  # entered in Numo9 before the import
        bank = BankAccount.objects.get(gl_account__code="1010")
        record_bank_transaction(
            MoneySpec(
                kind="spend",
                bank_account=bank,
                date=dt.date(2026, 7, 7),
                lines=[
                    MoneyLine(account=Account.objects.get(code="6300"), amount=Decimal("25.00"))
                ],
                reference="FEE-7",
                tax_mode="no_tax",
            )
        )
    report = run_loaders(batch, "bank_lines")["bank_lines"]
    assert report.counts["create"] == 0 and len(report.totals["duplicates"]) == 1
    with org_context(org):
        assert gl_balance("1010", dt.date(2026, 7, 31)) == Decimal("475.00")


@settings(
    max_examples=6, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(
    st.lists(
        st.tuples(
            st.booleans(),
            st.decimals(min_value=Decimal("1.00"), max_value=Decimal("900.00"), places=2),
            st.integers(min_value=1, max_value=28),
        ),
        min_size=1,
        max_size=6,
    )
)
def test_property_bank_balance_equals_xero(moves: list[tuple[bool, Decimal, int]]) -> None:
    data = Dataset()
    who = data.contact("Counterparty Ltd", "supplier")
    data.balance("1010", "10000.00")
    data.close_opening()
    for n, (spend, amount, day) in enumerate(moves):
        when = dt.date(2026, 7, day)
        if spend:
            data.spend(when, who, "6200", amount, f"S-{n}")
        else:
            data.receive(when, who, "4100", amount, f"R-{n}")
    org = import_org()
    batch = decided_batch(org, data.files(month_end_tbs=False))
    reports = run_loaders(batch)
    assert reports["bank_lines"].counts["reject"] == 0, reports["bank_lines"].rejects
    with org_context(org):
        end = dt.date(2026, 7, 31)
        assert gl_balance("1010", end) == data.balances(end)["1010"]
