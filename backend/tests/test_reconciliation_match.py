"""F-05-T05 — match service: 1:1, 1:n and n:1 with a cent-equality check, atomic, audited.

Acceptance: mismatched totals → 422 with the difference amount. Also: n:m and empty sides are
refused; a line or journal line already matched → 409; ignored lines, another account's journal
line, voided transactions and accounts that don't reconcile are refused; a refusal writes
nothing."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.audit.models import AuditEvent
from numo9.banking.models import (
    ReconciliationMatch,
    StatementLine,
    StatementLineStatus,
)
from numo9.banking.reconciliation.errors import ReconcileError
from numo9.banking.reconciliation.matching import match
from numo9.banking.reconciliation.settings import update_reconciliation_settings
from numo9.banking.transactions import void_bank_transaction
from numo9.tenancy.context import org_context
from tests.reconciliation_helpers import books, ledger_ref, line, money, refused

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def made() -> dict[str, Any]:
    return books()


def test_one_to_one(made: dict[str, Any]) -> None:
    stmt = line(made, "-42.17", "PETRO-CANADA")
    spent = money(made, "spend", "42.17")
    made_match = match([stmt], [ledger_ref(made, spent)], user=made["owner"])
    assert (made_match.kind, made_match.total, made_match.matched_by) == (
        "one_to_one",
        D("-42.17"),
        made["owner"],
    )
    with org_context(made["org"]):
        stored = StatementLine.objects.get(pk=stmt.pk)
        assert stored.reconciled and stored.status == StatementLineStatus.MATCHED
        event = AuditEvent.objects.get(action="banking.reconciliation.matched")
        assert event.meta["ledger_lines"] == [ledger_ref(made, spent)]
        assert event.meta["statement_lines"] == [str(stmt.public_id)]


def test_one_to_many_and_many_to_one(made: dict[str, Any]) -> None:
    deposit = line(made, "300.00", "DEPOSIT")
    parts = [money(made, "receive", amount) for amount in ("100.00", "200.00")]
    one_many = match([deposit], [ledger_ref(made, p) for p in parts], user=made["owner"])
    assert one_many.kind == "one_to_many"
    with org_context(made["org"]):
        assert one_many.ledger_items.count() == 2
    halves = [line(made, "-50.00", "CARD 1/2"), line(made, "-70.00", "CARD 2/2")]
    spent = money(made, "spend", "120.00")
    many_one = match(halves, [ledger_ref(made, spent)], user=made["owner"])
    assert many_one.kind == "many_to_one" and many_one.total == D("-120.00")
    with org_context(made["org"]):
        assert many_one.statement_lines.count() == 2


def test_mismatched_totals_422_with_difference(made: dict[str, Any]) -> None:
    deposit = line(made, "1000.00", "DEPOSIT")
    received = money(made, "receive", "990.00")
    with refused("banking.reconcile.difference", 422):
        match([deposit], [ledger_ref(made, received)], user=made["owner"])
    try:
        match([deposit], [ledger_ref(made, received)], user=made["owner"])
    except ReconcileError as error:
        assert error.data == {"statement": "1000.00", "ledger": "990.00", "difference": "10.00"}
        assert "a difference of 10.00" in error.messages[0]
    with org_context(made["org"]):
        assert ReconciliationMatch.objects.count() == 0
        assert not StatementLine.objects.get(pk=deposit.pk).reconciled


def test_refusals(made: dict[str, Any]) -> None:
    a, b = line(made, "10.00", "A"), line(made, "20.00", "B")
    t1, t2 = money(made, "receive", "15.00"), money(made, "receive", "15.00")
    with refused("banking.reconcile.many_to_many"):
        match([a, b], [ledger_ref(made, t1), ledger_ref(made, t2)], user=made["owner"])
    with refused("banking.reconcile.ledger_required"):
        match([a], [], user=made["owner"])
    with refused("banking.reconcile.lines_required"):
        match([], [ledger_ref(made, t1)], user=made["owner"])
    with refused("banking.reconcile.ledger_ref_invalid"):
        match([a], ["nonsense"], user=made["owner"])

    ten = money(made, "receive", "10.00")
    match([a], [ledger_ref(made, ten)], user=made["owner"])
    with refused("banking.reconcile.line_matched", 409):
        match([a], [ledger_ref(made, money(made, "receive", "10.00"))], user=made["owner"])
    again = line(made, "10.00", "A again")
    with refused("banking.reconcile.ledger_line_matched", 409):
        match([again], [ledger_ref(made, ten)], user=made["owner"])

    ignored = line(made, "5.00", "IGNORE ME", status=StatementLineStatus.IGNORED)
    with refused("banking.reconcile.line_ignored"):
        match([ignored], [ledger_ref(made, money(made, "receive", "5.00"))], user=made["owner"])

    elsewhere = money(made, "receive", "20.00", bank=made["savings"])
    with refused("banking.reconcile.ledger_line_unknown"):
        match([b], [ledger_ref(made, elsewhere, made["savings"])], user=made["owner"])

    voided = money(made, "receive", "20.00")
    void_bank_transaction(voided, user=made["owner"])
    with refused("banking.reconcile.ledger_line_not_posted"):
        match([b], [ledger_ref(made, voided)], user=made["owner"])

    savings_line = line(made, "20.00", "SAV", bank=made["savings"])
    with refused("banking.reconcile.lines_mixed_accounts"):
        match(
            [b, savings_line],
            [ledger_ref(made, money(made, "receive", "40.00"))],
            user=made["owner"],
        )

    update_reconciliation_settings(made["bank"], enabled=False)
    with refused("banking.reconcile.disabled", 409):
        match([b], [ledger_ref(made, money(made, "receive", "20.00"))], user=made["owner"])
