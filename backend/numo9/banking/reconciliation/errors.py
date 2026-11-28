"""Refusals of the reconciliation services (F-05): ``ReconcileError`` carries a stable ``code``,
``params`` and the HTTP ``status`` the API answers with (``api.refused``):

====  =========================================================================================
400   bad input — a reason is missing, an unknown line, an opening balance without its date
403   ``banking.reconcile.locked`` — unreconciling in a locked Bank period without
      ``accounting.banking.unlock`` (the message names the lock)
409   state conflicts — reconciliation disabled on the account, a line already matched
422   ``banking.reconcile.difference`` — the two sides don't total the same to the cent
      (``params["difference"]``: statement − ledger)
====  =========================================================================================
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError


class ReconcileError(ValidationError):
    """A reconciliation action the rules refuse."""

    def __init__(
        self, message: str, *, code: str, status: int = 400, params: dict[str, Any] | None = None
    ) -> None:
        super().__init__(message, code=code, params=params)
        self.status = status
        self.data: dict[str, Any] = dict(params or {})
