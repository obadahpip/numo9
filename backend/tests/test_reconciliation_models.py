"""F-05-T02 — ``ReconciliationMatch`` (statement lines and journal lines of a bank account), the
``reconciled`` flag on statement lines, and the database constraints: one active match per
statement line (a second active match on the same line → integrity error) and per journal line;
an unreconciled match needs a reason and frees its lines."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from numo9.banking.models import (
    ReconciliationLedgerItem,
    ReconciliationMatch,
    ReconciliationStatementItem,
)
from numo9.tenancy.context import org_context
from tests.reconciliation_helpers import DAY, bank_line, books, line, money

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def made() -> dict[str, Any]:
    return books()


def _match(made: dict[str, Any], stmt: Any, journal_line: Any) -> ReconciliationMatch:
    org = made["org"]
    match = ReconciliationMatch(
        organisation=org, bank_account=made["bank"], kind="one_to_one", total=D("50.00"), date=DAY
    )
    match.save()
    ReconciliationStatementItem.objects.create(
        organisation=org, match=match, statement_line=stmt, amount=stmt.amount
    )
    ReconciliationLedgerItem.objects.create(
        organisation=org,
        match=match,
        entry_id=journal_line.entry_id,
        line_id=journal_line.id,
        line_no=journal_line.line_no,
        amount=journal_line.amount,
    )
    return match


def test_one_active_match_per_statement_line(made: dict[str, Any]) -> None:
    stmt = line(made, "50.00", "DEPOSIT")
    first = money(made, "receive", "50.00")
    second = money(made, "receive", "50.00")
    with org_context(made["org"]):
        assert stmt.reconciled is False
        match = _match(made, stmt, bank_line(first.journal_entry, made["bank"]))
        assert [s.pk for s in match.statement_lines.all()] == [stmt.pk]
        assert [x.id for x in match.ledger_lines] == [
            bank_line(first.journal_entry, made["bank"]).id
        ]
        with pytest.raises(IntegrityError), transaction.atomic():
            _match(made, stmt, bank_line(second.journal_entry, made["bank"]))


def test_one_active_match_per_journal_line(made: dict[str, Any]) -> None:
    one, two = line(made, "50.00", "A"), line(made, "50.00", "B")
    paid = money(made, "receive", "50.00")
    with org_context(made["org"]):
        journal_line = bank_line(paid.journal_entry, made["bank"])
        _match(made, one, journal_line)
        with pytest.raises(IntegrityError), transaction.atomic():
            _match(made, two, journal_line)


def test_reversed_match_frees_its_lines_and_needs_a_reason(made: dict[str, Any]) -> None:
    stmt = line(made, "50.00", "DEPOSIT")
    paid = money(made, "receive", "50.00")
    with org_context(made["org"]):
        journal_line = bank_line(paid.journal_entry, made["bank"])
        match = _match(made, stmt, journal_line)
        match.reversed_at = timezone.now()
        with pytest.raises(IntegrityError), transaction.atomic():
            match.save()
        match.reason = "Wrong deposit"
        match.save()
        match.statement_items.update(active=False)
        match.ledger_items.update(active=False)
        again = _match(made, stmt, journal_line)
        assert again.is_active and not ReconciliationMatch.objects.get(pk=match.pk).is_active
