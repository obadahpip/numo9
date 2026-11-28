"""F-05-T10 — reconciliation report: statement balance, reconciled ledger balance, unreconciled
statement lines, unpresented ledger items, difference.

Acceptance (integration): on the fixture the reconciled balance equals the statement balance.
The fixture starts mid-history (opening reconciled balance 1,000.00 on 31 May), imports June's
statement with its closing balance, and matches every line; a second month leaves one line
unmatched and one cheque unpresented."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.banking.reconciliation.matching import match
from numo9.banking.reconciliation.report import reconciliation_report
from numo9.banking.reconciliation.settings import update_reconciliation_settings
from numo9.banking.transactions import void_bank_transaction
from numo9.tenancy.context import org_context
from tests.reconciliation_helpers import books, ledger_ref, line, money

pytestmark = pytest.mark.django_db
D = Decimal
MAY31, JUNE30 = dt.date(2026, 5, 31), dt.date(2026, 6, 30)


@pytest.fixture
def made() -> dict[str, Any]:
    made = books()
    money(made, "receive", "1000.00", date=dt.date(2026, 5, 2))  # before reconciliation began
    update_reconciliation_settings(made["bank"], opening_balance="1000.00", opening_date=MAY31)
    return made


def _june(made: dict[str, Any]) -> list[tuple[Any, Any]]:
    pairs = []
    for amount, day, text in (
        ("500.00", 3, "DEPOSIT"),
        ("-42.17", 10, "PETRO-CANADA"),
        ("-120.00", 15, "HYDRO ONE"),
        ("250.00", 28, "E-TRANSFER"),
    ):
        when = dt.date(2026, 6, day)
        kind = "receive" if amount[0] != "-" else "spend"
        txn = money(made, kind, amount.lstrip("-"), date=when)
        pairs.append((line(made, amount, text, date=when), txn))
    return pairs


def _statement_balance(made: dict[str, Any], amount: str, day: dt.date) -> None:
    bank = made["bank"]
    with org_context(made["org"]):
        bank.statement_balance, bank.statement_balance_date = D(amount), day
        bank.save()


def test_reconciled_balance_equals_statement_balance(made: dict[str, Any]) -> None:
    pairs = _june(made)
    _statement_balance(made, "1587.83", JUNE30)  # 1,000 + 500 − 42.17 − 120 + 250
    for stmt, txn in pairs:
        match([stmt], [ledger_ref(made, txn)], user=made["owner"])
    report = reconciliation_report(made["bank"])
    assert report.as_of == JUNE30 and report.statement_balance_source == "statement"
    assert report.reconciled_balance == report.statement_balance == D("1587.83")
    assert report.difference == D("0.00")
    assert report.unreconciled_lines == [] and report.unpresented == []
    assert report.ledger_balance == D("1587.83")
    assert (report.reconciled_count, report.line_count) == (4, 4)


def test_unreconciled_lines_and_unpresented_items(made: dict[str, Any]) -> None:
    pairs = _june(made)
    for stmt, txn in pairs[:3]:
        match([stmt], [ledger_ref(made, txn)], user=made["owner"])
    cheque = money(made, "spend", "75.00", date=dt.date(2026, 6, 29))  # not yet cashed
    voided = money(made, "spend", "10.00", date=dt.date(2026, 6, 20))
    void_bank_transaction(voided, user=made["owner"])  # a pair that nets to zero: left out
    report = reconciliation_report(made["bank"], as_of=JUNE30)
    assert report.statement_balance_source == "lines"
    assert report.statement_balance == D("1587.83")
    assert report.reconciled_balance == D("1337.83")  # the 250.00 line isn't matched yet
    assert report.difference == D("250.00")
    assert [line.description for line in report.unreconciled_lines] == ["E-TRANSFER"]
    assert report.unreconciled_total == D("250.00")
    unpresented = sorted(c.amount for c in report.unpresented)
    assert unpresented == [D("-75.00"), D("250.00")]
    assert report.ledger_balance == D("1512.83")
    body = report.as_dict()
    assert body["difference"] == "250.00" and body["progress"] == {"reconciled": 3, "total": 4}
    assert body["unpresented"]["count"] == 2
    assert {r["amount"] for r in body["unpresented"]["results"]} == {"-75.00", "250.00"}
    assert cheque.total == D("75.00")


def test_as_of_cuts_the_period(made: dict[str, Any]) -> None:
    pairs = _june(made)
    for stmt, txn in pairs:
        match([stmt], [ledger_ref(made, txn)], user=made["owner"])
    mid = reconciliation_report(made["bank"], as_of=dt.date(2026, 6, 12))
    assert mid.statement_balance == mid.reconciled_balance == D("1457.83")
    assert mid.line_count == 2
