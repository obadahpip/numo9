"""F-05-T04 — the suggestion engine scores amount equality, date proximity (±7 days,
configurable), contact name similarity (rapidfuzz) and reference match, and returns the top 3
with their score.

Acceptance (fixture): at least 90 % of the correct matches are ranked first. The fixture has ten
statement lines, most with a decoy of the same amount (another contact, a farther date, another
reference), an invoice paid by e-transfer, both sides of a transfer and a line already coded by a
rule.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.banking.reconciliation.suggestions import suggest
from numo9.banking.transfers import record_transfer
from numo9.tenancy.context import org_context
from tests.contact_helpers import contact
from tests.reconciliation_helpers import bank_line, books, invoice, line, money

pytestmark = pytest.mark.django_db
D = Decimal
J = dt.date(2026, 6, 1)


def day(n: int) -> dt.date:
    return J + dt.timedelta(days=n - 1)


@pytest.fixture
def made() -> dict[str, Any]:
    return books()


def _people(made: dict[str, Any]) -> dict[str, Any]:
    org = made["org"]
    with org_context(org):
        return {
            name: contact(org, name, roles=["customer", "supplier"])
            for name in ("Acme Design Ltd", "Beta Corp", "Bell Canada", "Rogers Communications")
        }


def _ref(txn: Any, made: dict[str, Any], bank: Any = None) -> str:
    found = bank_line(txn.journal_entry, bank or made["bank"])
    return f"{txn.journal_entry.public_id}:{found.line_no}"


def test_fixture_ranks_90_percent_of_correct_matches_first(made: dict[str, Any]) -> None:
    who = _people(made)
    expected: list[tuple[Any, str]] = []

    right = money(made, "receive", "500.00", date=day(14), contact=who["Acme Design Ltd"])
    money(made, "receive", "500.00", date=day(15), contact=who["Beta Corp"])
    expected.append((line(made, "500.00", "DEPOSIT ACME DESIGN", date=day(15)), _ref(right, made)))

    right = money(made, "spend", "42.17", date=day(10), reference="Petro-Canada")
    expected.append((line(made, "-42.17", "PETRO-CANADA 0423", date=day(10)), _ref(right, made)))

    right = money(made, "spend", "1200.00", date=day(1), reference="Rent June")
    money(made, "spend", "1200.00", date=day(5), reference="Furniture")
    expected.append((line(made, "-1200.00", "RENT JUNE", date=day(1)), _ref(right, made)))

    owed = invoice(made, "100.00", due=day(30))  # 113.00
    paid_by = line(made, "113.00", f"E-TRANSFER {owed.number}", date=day(18))
    expected.append((paid_by, f"invoice:{owed.public_id}"))

    transfer = record_transfer(
        made["bank"], made["savings"], date=day(21), amount="500.00", user=made["owner"]
    )
    money(made, "spend", "500.00", date=day(20))
    assert transfer.journal_entry is not None
    out = line(made, "-500.00", "TFR TO SAVINGS", date=day(20))
    expected.append((out, f"{transfer.journal_entry.public_id}:2"))
    into = line(made, "500.00", "TFR FROM CHQ", date=day(21), bank=made["savings"])
    expected.append((into, f"{transfer.journal_entry.public_id}:1"))

    right = money(made, "spend", "89.99", date=day(12), contact=who["Bell Canada"])
    money(made, "spend", "89.99", date=day(13), contact=who["Rogers Communications"])
    expected.append(
        (line(made, "-89.99", "BELL CANADA", payee="Bell", date=day(12)), _ref(right, made))
    )

    right = money(made, "receive", "250.00", date=day(8))
    money(made, "receive", "250.00", date=day(2))
    expected.append((line(made, "250.00", "DEPOSIT", date=day(8)), _ref(right, made)))

    right = money(made, "spend", "15.00", date=day(30))
    money(made, "spend", "15.00", date=day(30))
    coded = line(made, "-15.00", "SERVICE CHARGE", date=day(30), bank_transaction=right)
    expected.append((coded, _ref(right, made)))

    right = money(made, "spend", "60.00", date=day(19), reference="Uber")
    money(made, "spend", "60.00", date=day(18), reference="Lunch")
    expected.append((line(made, "-60.00", "UBER TRIP", date=day(18)), _ref(right, made)))

    first_right = 0
    for stmt, wanted in expected:
        found = suggest(stmt)
        assert 1 <= len(found) <= 3
        top = found[0]
        invoice_key = f"invoice:{top.invoice.public_id}" if top.invoice else ""
        key = top.ledger.ref if top.ledger is not None else invoice_key
        first_right += key == wanted
        assert [s.score for s in found] == sorted((s.score for s in found), reverse=True)
        assert all(0 < s.score <= 100 for s in found)
    assert first_right / len(expected) >= 0.9, first_right


def test_scores_and_reasons(made: dict[str, Any]) -> None:
    who = _people(made)
    paid = money(made, "receive", "500.00", date=day(14), contact=who["Acme Design Ltd"])
    stmt = line(made, "500.00", "DEPOSIT ACME DESIGN", date=day(15))
    (only,) = suggest(stmt)
    assert only.ledger is not None and only.ledger.ref == _ref(paid, made)
    assert only.reasons == {"amount": 40, "date": 26, "contact": 15}
    assert only.score == 81
    body = only.as_dict()
    assert body["ledger_line"]["kind"] == "bank_transaction" and body["amount"] == "500.00"


def test_amount_window_and_limits(made: dict[str, Any]) -> None:
    for n in (1, 2, 3, 4, 5):
        money(made, "spend", "20.00", date=day(10 + n))
    money(made, "spend", "20.01", date=day(10))  # another amount: never suggested
    money(made, "spend", "20.00", date=day(25))  # 15 days away: outside ±7
    stmt = line(made, "-20.00", "COFFEE", date=day(10))
    found = suggest(stmt)
    assert len(found) == 3 and [s.days for s in found] == [1, 2, 3]
    assert len(suggest(stmt, limit=10)) == 5
    assert len(suggest(stmt, window=1, limit=10)) == 1
    assert len({s.ledger.ref for s in suggest(stmt, limit=10) if s.ledger}) == 5  # no duplicates
    assert suggest(line(made, "-999.00", "NOTHING", date=day(10))) == []


def test_voided_transactions_are_not_suggested(made: dict[str, Any]) -> None:
    from numo9.banking.transactions import void_bank_transaction

    txn = money(made, "spend", "33.00", date=day(5))
    void_bank_transaction(txn, user=made["owner"])
    assert suggest(line(made, "-33.00", "GONE", date=day(5))) == []
