"""The engagement state machine (O-02-T03).

``ALLOWED`` is the table of moves; ``transition(engagement, to, user=…, reason=…, via=…)`` checks
the move and its guard, changes the status under a row lock and writes one append-only
``EngagementTransition`` (actor, reason, via) — every change, nothing else. A move outside the
table, or one a guard refuses, raises ``InvalidTransition`` (code, message, the allowed targets);
the API answers it with 409 and the reason (O-02-T11).

    proposed → awaiting_signature → engaged → in_progress → in_review → completed → billed
    awaiting_signature → proposed (letter withdrawn); proposed → engaged (no letter, reason);
    in_review → in_progress and completed → in_review (sent back, reason)
    any state but billed / cancelled ──► cancelled (reason); billed ──► cancelled only with the
    credit-note decision (O-02-T15)

Guards:

- ``→ awaiting_signature`` and ``awaiting_signature → engaged / proposed`` only through the
  signature flow (``via="signature"``, O-02-T07): sending a letter, signing it, withdrawing it;
- ``proposed → engaged`` without a letter needs a reason;
- sending back (``in_review → in_progress``, ``completed → in_review``) needs a reason;
- ``completed → billed`` only through billing (``via="billing"``, O-02-T10);
- ``→ cancelled`` needs a reason; from ``billed`` also ``meta["credit_note"]`` — the decision on
  the invoice already issued (O-02-T15).

``TRANSITION_HOOKS`` — ``hook(engagement, transition)`` called inside the transaction after each
move: the queued domain event for tasks (O-02-T08) and the notifications (O-02-T16) subscribe.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from .models import Engagement, EngagementStatus, EngagementTransition

S = EngagementStatus

ALLOWED: dict[str, frozenset[str]] = {
    S.PROPOSED: frozenset({S.AWAITING_SIGNATURE, S.ENGAGED, S.CANCELLED}),
    S.AWAITING_SIGNATURE: frozenset({S.ENGAGED, S.PROPOSED, S.CANCELLED}),
    S.ENGAGED: frozenset({S.IN_PROGRESS, S.CANCELLED}),
    S.IN_PROGRESS: frozenset({S.IN_REVIEW, S.CANCELLED}),
    S.IN_REVIEW: frozenset({S.IN_PROGRESS, S.COMPLETED, S.CANCELLED}),
    S.COMPLETED: frozenset({S.BILLED, S.IN_REVIEW, S.CANCELLED}),
    S.BILLED: frozenset({S.CANCELLED}),
    S.CANCELLED: frozenset(),
}

#: Moves a person makes from the board (the others belong to a flow: signature, billing).
MANUAL: dict[str, frozenset[str]] = {
    S.PROPOSED: frozenset({S.ENGAGED, S.CANCELLED}),
    S.AWAITING_SIGNATURE: frozenset({S.CANCELLED}),
    S.ENGAGED: frozenset({S.IN_PROGRESS, S.CANCELLED}),
    S.IN_PROGRESS: frozenset({S.IN_REVIEW, S.CANCELLED}),
    S.IN_REVIEW: frozenset({S.IN_PROGRESS, S.COMPLETED, S.CANCELLED}),
    S.COMPLETED: frozenset({S.IN_REVIEW, S.CANCELLED}),
    S.BILLED: frozenset({S.CANCELLED}),
    S.CANCELLED: frozenset(),
}

TRANSITION_HOOKS: list[Callable[[Engagement, EngagementTransition], None]] = []


class InvalidTransition(ValidationError):
    def __init__(self, message: str, code: str, allowed: frozenset[str] = frozenset()) -> None:
        super().__init__(message, code=code)
        self.allowed = sorted(allowed)


def label(status: str) -> str:
    return str(S(status).label) if status in S.values else status


def _flow(via: str, needed: str, message: str, code: str) -> None:
    if via != needed:
        raise InvalidTransition(message, code)


def guard(engagement: Engagement, to: str, *, reason: str, via: str, meta: dict[str, Any]) -> None:
    """Raise ``InvalidTransition`` when the move's guard refuses it (module docstring)."""
    current = engagement.status
    if to == S.AWAITING_SIGNATURE or (current == S.AWAITING_SIGNATURE and to != S.CANCELLED):
        _flow(
            via,
            "signature",
            _("Use the letter's Send for signature / signing: that status follows the signature."),
            "practice.engagement.signature_flow",
        )
    if current == S.PROPOSED and to == S.ENGAGED and not reason:
        raise InvalidTransition(
            _("Say why the engagement starts without a signed letter."),
            "practice.engagement.reason_required",
        )
    if (current, to) in {(S.IN_REVIEW, S.IN_PROGRESS), (S.COMPLETED, S.IN_REVIEW)} and not reason:
        raise InvalidTransition(
            _("Say why the engagement goes back."), "practice.engagement.reason_required"
        )
    if to == S.BILLED:
        _flow(
            via,
            "billing",
            _("Bill the engagement: it is marked billed when its invoice is created."),
            "practice.engagement.billing_flow",
        )
    if to == S.CANCELLED:
        if not reason:
            raise InvalidTransition(
                _("Say why the engagement is cancelled."), "practice.engagement.reason_required"
            )
        if current == S.BILLED and meta.get("credit_note") not in ("issue", "keep"):
            raise InvalidTransition(
                _(
                    "This engagement was billed: decide first whether to issue a credit note for "
                    "its invoice."
                ),
                "practice.engagement.credit_note_decision",
            )


def check(
    engagement: Engagement, to: str, *, reason: str = "", via: str = "", meta: Any = None
) -> None:
    allowed = ALLOWED.get(engagement.status, frozenset())
    if to not in allowed:
        raise InvalidTransition(
            _("An engagement can't go from %(from)s to %(to)s.")
            % {"from": label(engagement.status), "to": label(to)},
            "practice.engagement.invalid_transition",
            allowed,
        )
    guard(engagement, to, reason=reason, via=via, meta=dict(meta or {}))


def record(
    engagement: Engagement,
    from_status: str,
    to_status: str,
    *,
    user: Any = None,
    reason: str = "",
    via: str = "",
    meta: dict[str, Any] | None = None,
) -> EngagementTransition:
    person = user if getattr(user, "is_authenticated", False) else None
    row = EngagementTransition(
        practice_id=engagement.practice_id,
        engagement=engagement,
        from_status=from_status,
        to_status=to_status,
        created_by=person,
        actor_label=(f"{person.name} <{person.email}>" if person else _("System"))[:300],
        reason=reason,
        via=via,
        meta=meta or {},
    )
    row.save()
    return row


@transaction.atomic
def transition(
    engagement: Engagement,
    to: str,
    *,
    user: Any = None,
    reason: str = "",
    via: str = "",
    meta: dict[str, Any] | None = None,
) -> EngagementTransition:
    """Move ``engagement`` to ``to`` (module docstring); returns the transition row."""
    locked = Engagement._base_manager.select_for_update().get(pk=engagement.pk)
    reason = " ".join((reason or "").split())
    check(locked, to, reason=reason, via=via, meta=meta)
    before = locked.status
    locked.status = to
    fields = ["status", "updated_at"]
    if to == S.CANCELLED:
        locked.cancelled_reason = reason
        fields.append("cancelled_reason")
    locked.save(update_fields=fields)
    engagement.status, engagement.cancelled_reason = locked.status, locked.cancelled_reason
    row = record(locked, before, to, user=user, reason=reason, via=via, meta=meta)
    for hook in TRANSITION_HOOKS:
        hook(locked, row)
    return row
