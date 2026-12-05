"""Revealing a worker's SIN or bank details, audited (M-01-T08).

``reveal(worker, what, user, ip)`` returns the clear value (``"sin"`` → the 9 digits, ``"bank"`` →
``pii.Bank``) and writes the audit event ``security.value.revealed`` — the same action as the S-03
generic reveal — on the worker with ``meta.field`` (``sin`` / ``bank``), the user and the IP
address (the request's, or the one given). The value is never written to the event. Permission
and re-authentication are checked by the API before this is called (M-01-T09 / T10).

Changes to the values are audited by ``AuditedModel``: the encrypted columns appear as
``{"masked": true}`` on both sides ("SIN changed by Dana Owen") and the cached last digits are not
part of the history.
"""

from __future__ import annotations

from typing import Any, Literal

from numo9.audit.models import AuditEvent
from numo9.audit.service import record

from . import pii
from .models import Worker

REVEALED = "security.value.revealed"
Revealable = Literal["sin", "bank"]


def reveal(worker: Worker, what: Revealable, user: Any, ip: str | None = None) -> str | pii.Bank:
    value: str | pii.Bank = pii.plain_sin(worker) if what == "sin" else pii.plain_bank(worker)
    record(REVEALED, obj=worker, meta={"field": what}, actor=user, ip=ip)
    return value


def reveals(worker: Worker) -> list[AuditEvent]:
    """The worker's reveal events, newest first (the profile's Audit tab)."""
    return list(
        AuditEvent.objects.filter(
            action=REVEALED, object_type="people.Worker", object_id=str(worker.public_id)
        ).order_by("-created_at")
    )
