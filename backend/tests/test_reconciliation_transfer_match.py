"""F-06-T04 — transfer auto-match: a statement line on either account equal to the transfer
amount within ±3 days suggests the transfer's side on that account with the top score (type
bonus).

Acceptance (integration): both statement lines match the same transfer, each to its own side.
Also: the transfer outranks a spend of the same amount on the line's own date; a transfer side is
suggested within 3 days even when the account's window is shorter, never beyond; a side on the
other account is never offered."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from numo9.banking.reconciliation.matching import match
from numo9.banking.reconciliation.settings import update_reconciliation_settings
from numo9.banking.reconciliation.suggestions import TRANSFER_BONUS, suggest
from numo9.banking.transfers import record_transfer
from numo9.tenancy.context import org_context
from tests.reconciliation_helpers import bank_line, books, line, money

pytestmark = pytest.mark.django_db


@pytest.fixture
def made() -> dict[str, Any]:
    return books()


def _side(transfer: Any, bank: Any) -> str:
    found = bank_line(transfer.journal_entry, bank)
    return f"{transfer.journal_entry.public_id}:{found.line_no}"


def test_both_statement_lines_match_the_same_transfer(made: dict[str, Any]) -> None:
    chequing, savings = made["bank"], made["savings"]
    transfer = record_transfer(
        chequing, savings, date=dt.date(2026, 6, 12), amount="500.00", user=made["owner"]
    )
    money(made, "spend", "500.00", date=dt.date(2026, 6, 10))  # same amount, the line's date
    out = line(made, "-500.00", "ONLINE TFR TO 1234", date=dt.date(2026, 6, 10))
    into = line(made, "500.00", "ONLINE TFR FROM 9876", date=dt.date(2026, 6, 13), bank=savings)

    top_out = suggest(out)[0]
    top_in = suggest(into)[0]
    assert top_out.ledger is not None and top_in.ledger is not None
    assert top_out.ledger.ref == _side(transfer, chequing)
    assert top_in.ledger.ref == _side(transfer, savings)
    assert top_out.reasons["transfer"] == top_in.reasons["transfer"] == TRANSFER_BONUS
    assert top_out.score > suggest(out)[1].score  # above the spend dated the same day
    assert all(
        s.ledger and s.ledger.ref != _side(transfer, savings) for s in suggest(out, limit=10)
    )

    first = match([out], [top_out.ledger.ref], user=made["owner"])
    second = match([into], [top_in.ledger.ref], user=made["owner"])
    with org_context(made["org"]):
        entries = {item.entry_id for m in (first, second) for item in m.ledger_items.all()}
    assert entries == {transfer.journal_entry_id}


def test_three_days_with_a_shorter_window_never_beyond(made: dict[str, Any]) -> None:
    update_reconciliation_settings(made["bank"], date_window=1)
    near = record_transfer(
        made["bank"], made["savings"], date=dt.date(2026, 6, 13), amount="75.00", user=made["owner"]
    )
    record_transfer(
        made["bank"], made["savings"], date=dt.date(2026, 6, 20), amount="75.00", user=made["owner"]
    )
    money(made, "spend", "75.00", date=dt.date(2026, 6, 13))  # 3 days: outside the 1-day window
    with org_context(made["org"]):
        made["bank"].refresh_from_db()
    stmt = line(made, "-75.00", "TFR", date=dt.date(2026, 6, 10))
    found = suggest(stmt, limit=10)
    assert [s.ledger.ref for s in found if s.ledger] == [_side(near, made["bank"])]
