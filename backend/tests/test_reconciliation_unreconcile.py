"""F-05-T09 — unreconcile with a reason; blocked in a locked Bank period without
``accounting.banking.unlock`` (the plan's ``bank.unlock``).

Acceptance: a locked period → 403 naming the lock. Also: the reason is required; the lines go
back to Coded / Uncoded and can be matched again; the permission passes the lock (audited); a
match is unreconciled once; a line whose transaction was later reversed can be unreconciled."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.audit.models import AuditEvent
from numo9.banking.models import StatementLine, StatementLineStatus
from numo9.banking.permissions import BANKING_UNLOCK
from numo9.banking.reconciliation.create import Coding, create_from_line
from numo9.banking.reconciliation.errors import ReconcileError
from numo9.banking.reconciliation.matching import match, unreconcile, unreconcile_line
from numo9.banking.transactions import MoneyLine, void_bank_transaction
from numo9.orgsettings.models import LockDate
from numo9.rbac.resolver import has_perm
from numo9.tenancy.context import org_context
from tests.reconciliation_helpers import DAY, books, ledger_ref, line, money, refused

pytestmark = pytest.mark.django_db


@pytest.fixture
def made() -> dict[str, Any]:
    return books()


def _stored(made: dict[str, Any], stmt: Any) -> StatementLine:
    with org_context(made["org"]):
        found: StatementLine = StatementLine.objects.get(pk=stmt.pk)
        return found


def _lock(made: dict[str, Any], day: dt.date) -> None:
    with org_context(made["org"]):
        LockDate(organisation=made["org"], module="bank", level="everyone", date=day).save()


def test_unreconcile_with_reason_frees_the_lines(made: dict[str, Any]) -> None:
    stmt = line(made, "50.00", "DEPOSIT")
    received = money(made, "receive", "50.00")
    made_match = match([stmt], [ledger_ref(made, received)], user=made["owner"])
    with refused("banking.reconcile.reason_required"):
        unreconcile(made_match, reason="  ", user=made["owner"])
    undone = unreconcile(made_match, reason="Matched to the wrong deposit", user=made["owner"])
    assert undone.reversed_at is not None and undone.reversed_by == made["owner"]
    stored = _stored(made, stmt)
    assert not stored.reconciled and stored.status == StatementLineStatus.UNCODED
    with org_context(made["org"]):
        event = AuditEvent.objects.get(action="banking.reconciliation.unreconciled")
        assert event.meta["reason"] == "Matched to the wrong deposit"
        assert event.meta["lock_passed"] is None
    with refused("banking.reconcile.already_unreconciled", 409):
        unreconcile(made_match, reason="again", user=made["owner"])
    again = match([stored], [ledger_ref(made, received)], user=made["owner"])
    assert again.pk != made_match.pk


def test_created_line_goes_back_to_coded(made: dict[str, Any]) -> None:
    stmt = line(made, "-20.00", "FEE")
    create_from_line(
        stmt, coding=Coding([MoneyLine(made["fees"], Decimal("20.00"))]), user=made["owner"]
    )
    unreconcile_line(_stored(made, stmt), reason="Review the coding", user=made["owner"])
    stored = _stored(made, stmt)
    assert stored.status == StatementLineStatus.CODED and stored.bank_transaction_id is not None
    with refused("banking.reconcile.line_not_reconciled", 409):
        unreconcile_line(stored, reason="again", user=made["owner"])


def test_locked_period_403_names_the_lock(made: dict[str, Any]) -> None:
    stmt = line(made, "50.00", "DEPOSIT", date=DAY)
    received = money(made, "receive", "50.00", date=DAY)
    made_match = match([stmt], [ledger_ref(made, received)], user=made["owner"])
    _lock(made, dt.date(2026, 6, 30))
    adviser = made["adviser"]  # a practice accountant: the books, not critical permissions
    assert not has_perm(adviser, made["org"], BANKING_UNLOCK.key)
    with pytest.raises(ReconcileError) as blocked:
        unreconcile(made_match, reason="Wrong", user=adviser)
    assert (blocked.value.code, blocked.value.status) == ("banking.reconcile.locked", 403)
    message = blocked.value.messages[0]
    assert "Bank lock date is 2026-06-30" in message and "2026-06-15" in message
    assert blocked.value.data["date"] == "2026-06-30"
    assert _stored(made, stmt).reconciled

    assert has_perm(made["owner"], made["org"], BANKING_UNLOCK.key)
    unreconcile(made_match, reason="Owner corrects a locked month", user=made["owner"])
    assert not _stored(made, stmt).reconciled
    with org_context(made["org"]):
        event = AuditEvent.objects.get(action="banking.reconciliation.unreconciled")
        assert event.meta["lock_passed"] == {
            "module": "bank",
            "level": "everyone",
            "date": "2026-06-30",
        }


def test_system_user_is_stopped_by_the_lock(made: dict[str, Any]) -> None:
    stmt = line(made, "50.00", "DEPOSIT")
    made_match = match(
        [stmt], [ledger_ref(made, money(made, "receive", "50.00"))], user=made["owner"]
    )
    _lock(made, dt.date(2026, 6, 30))
    with refused("banking.reconcile.locked", 403):
        unreconcile(made_match, reason="Job", user=None)


def test_transaction_reversed_after_matching(made: dict[str, Any]) -> None:
    stmt = line(made, "-30.00", "CHQ 12")
    spent = money(made, "spend", "30.00")
    made_match = match([stmt], [ledger_ref(made, spent)], user=made["owner"])
    void_bank_transaction(spent, user=made["owner"])
    undone = unreconcile(made_match, reason="The cheque was voided", user=made["owner"])
    assert undone.reversed_at is not None
    assert _stored(made, stmt).status == StatementLineStatus.UNCODED
