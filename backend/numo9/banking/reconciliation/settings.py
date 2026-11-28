"""Per-account reconciliation settings (F-05-T03).

Reconciliation is **opt-in per bank account** and never blocks anything: an account with it
disabled posts, pays and reports exactly as one with it enabled (F-05-T15).

- ``enabled`` — ``BankAccount.is_reconciled_tracking``. Disabled hides the reconcile screens
  (the UI reads this flag); the reconcile *write* actions refuse with 409
  ``banking.reconcile.disabled``; reading (report, suggestions) and unreconciling still work, and
  matches made while it was enabled are kept.
- ``opening_balance`` / ``opening_date`` — the balance already reconciled when reconciliation
  started mid-history. Statement and ledger lines dated on or before ``opening_date`` are covered
  by it and left out of the report. A non-zero opening balance needs its date
  (``banking.reconcile.opening_date_required``).
- ``date_window`` — how many days apart a statement line and a ledger line may be for a
  suggestion (default 7, 0–60, ``banking.reconcile.window_invalid``).

``reconciliation_settings(bank)`` reads them; ``update_reconciliation_settings(bank, ...)`` changes
the fields given (``UNSET`` = keep) and saves the account (audited like any change of it).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from ..models import BankAccount
from .errors import ReconcileError

CENT = Decimal("0.01")
DEFAULT_WINDOW = 7
MAX_WINDOW = 60


class _Unset:
    def __repr__(self) -> str:
        return "UNSET"


UNSET: Any = _Unset()


@dataclass(frozen=True)
class ReconciliationSettings:
    enabled: bool
    opening_balance: Decimal
    opening_date: dt.date | None
    date_window: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "opening_balance": f"{self.opening_balance:.2f}",
            "opening_date": self.opening_date.isoformat() if self.opening_date else None,
            "date_window": self.date_window,
        }


def reconciliation_settings(bank: BankAccount) -> ReconciliationSettings:
    return ReconciliationSettings(
        enabled=bool(bank.is_reconciled_tracking),
        opening_balance=Decimal(bank.reconciliation_opening_balance or 0).quantize(CENT),
        opening_date=bank.reconciliation_opening_date,
        date_window=int(bank.reconciliation_date_window),
    )


def require_enabled(bank: BankAccount) -> None:
    """Refuse a reconcile write on an account that doesn't reconcile (409)."""
    if not bank.is_reconciled_tracking:
        raise ReconcileError(
            _(
                "Reconciliation is turned off for %(name)s. Turn it on in the account's "
                "reconciliation settings to match statement lines."
            ),
            code="banking.reconcile.disabled",
            status=409,
            params={"name": bank.display_name},
        )


def _money(value: Any) -> Decimal:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        amount = Decimal("NaN")
    if not amount.is_finite() or amount != amount.quantize(CENT):
        raise ReconcileError(
            _("The opening reconciled balance is an amount with at most 2 decimals."),
            code="banking.reconcile.opening_balance_invalid",
        )
    return amount.quantize(CENT)


def update_reconciliation_settings(
    bank: BankAccount,
    *,
    enabled: Any = UNSET,
    opening_balance: Any = UNSET,
    opening_date: Any = UNSET,
    date_window: Any = UNSET,
) -> ReconciliationSettings:
    """Change the settings given (module docstring); returns them as saved."""
    with org_context(bank.organisation):
        changed: list[str] = []
        if enabled is not UNSET:
            bank.is_reconciled_tracking = bool(enabled)
            changed.append("is_reconciled_tracking")
        if opening_balance is not UNSET:
            bank.reconciliation_opening_balance = _money(opening_balance or 0)
            changed.append("reconciliation_opening_balance")
        if opening_date is not UNSET:
            bank.reconciliation_opening_date = opening_date
            changed.append("reconciliation_opening_date")
        if date_window is not UNSET:
            window = int(date_window) if str(date_window).strip().isdigit() else -1
            if not 0 <= window <= MAX_WINDOW:
                raise ReconcileError(
                    _("The date window is 0 to %(max)d days."),
                    code="banking.reconcile.window_invalid",
                    params={"max": MAX_WINDOW},
                )
            bank.reconciliation_date_window = window
            changed.append("reconciliation_date_window")
        if bank.reconciliation_opening_balance and bank.reconciliation_opening_date is None:
            raise ReconcileError(
                _("Give the date of the opening reconciled balance."),
                code="banking.reconcile.opening_date_required",
            )
        if changed:
            bank.save(update_fields=[*changed, "updated_at"])
        return reconciliation_settings(bank)
