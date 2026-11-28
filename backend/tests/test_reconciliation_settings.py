"""F-05-T03 — per-account reconciliation settings: the enabled flag, the opening reconciled
balance and its date, the suggestion window. Acceptance: disabling turns the reconcile actions
off (the flag the UI hides them by) while posting is unaffected."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.audit.models import AuditEvent
from numo9.banking.models import BankAccount, BankTransactionStatus
from numo9.banking.reconciliation.errors import ReconcileError
from numo9.banking.reconciliation.settings import (
    reconciliation_settings,
    require_enabled,
    update_reconciliation_settings,
)
from numo9.banking.services import create_bank_account
from numo9.tenancy.context import org_context
from tests.reconciliation_helpers import books, money

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def made() -> dict[str, Any]:
    return books()


def test_defaults_of_a_new_account(made: dict[str, Any]) -> None:
    fresh = create_bank_account(made["org"], type="chequing", display_name="RBC Chequing")
    found = reconciliation_settings(fresh)
    assert found.as_dict() == {
        "enabled": False,
        "opening_balance": "0.00",
        "opening_date": None,
        "date_window": 7,
    }
    with pytest.raises(ReconcileError) as refused:
        require_enabled(fresh)
    assert (refused.value.code, refused.value.status) == ("banking.reconcile.disabled", 409)


def test_update_and_audit(made: dict[str, Any]) -> None:
    bank = made["bank"]
    saved = update_reconciliation_settings(
        bank, opening_balance="1250.40", opening_date=dt.date(2026, 5, 31), date_window=10
    )
    assert (saved.opening_balance, saved.opening_date, saved.date_window) == (
        D("1250.40"),
        dt.date(2026, 5, 31),
        10,
    )
    with org_context(made["org"]):
        stored = BankAccount.objects.get(pk=bank.pk)
        assert stored.reconciliation_opening_balance == D("1250.40")
        event = AuditEvent.objects.filter(
            action="banking.bankaccount.updated", object_id=str(bank.public_id)
        ).latest("pk")
        assert "reconciliation_opening_balance" in event.changes


@pytest.mark.parametrize(
    ("fields", "code"),
    [
        ({"opening_balance": "10.00"}, "banking.reconcile.opening_date_required"),
        ({"opening_balance": "1.005"}, "banking.reconcile.opening_balance_invalid"),
        ({"date_window": 61}, "banking.reconcile.window_invalid"),
        ({"date_window": -1}, "banking.reconcile.window_invalid"),
    ],
)
def test_refusals(made: dict[str, Any], fields: dict[str, Any], code: str) -> None:
    with pytest.raises(ReconcileError) as refused:
        update_reconciliation_settings(made["bank"], **fields)
    assert refused.value.code == code


def test_disabling_leaves_posting_unaffected(made: dict[str, Any]) -> None:
    bank = made["bank"]
    off = update_reconciliation_settings(bank, enabled=False)
    assert off.enabled is False
    with pytest.raises(ReconcileError):
        require_enabled(bank)
    spent = money(made, "spend", "25.00")
    received = money(made, "receive", "100.00")
    assert spent.status == received.status == BankTransactionStatus.POSTED
    assert update_reconciliation_settings(bank, enabled=True).enabled is True
    require_enabled(bank)
