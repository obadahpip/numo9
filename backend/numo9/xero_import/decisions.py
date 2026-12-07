"""Mapping decisions (T-01-T07): proposals made by the mappers and the person's answers.

- ``propose(batch, kind, source_key, suggestion, reason)`` — stores or refreshes a proposal. A
  pending one takes the new suggestion; an answered one is kept as answered unless the
  suggestion itself changed (then it goes back to pending: the answer was about something else).
- ``decide(decision, action, final=…, user=…)`` — accept (``final`` = the suggestion), change
  (``final`` = what the person chose) or skip (``final`` = {}); dated and attributed. Each
  answer is one audited save (A-04).
- ``final_values(decision)`` — what the loaders use: the final values of an accepted / changed
  decision, ``None`` for skipped or pending.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.translation import gettext as _

from .models import Decision, DecisionKind, ImportBatch, MappingDecision

ACTIONS = (Decision.ACCEPTED, Decision.CHANGED, Decision.SKIPPED)


def propose(
    batch: ImportBatch,
    kind: str,
    source_key: str,
    suggestion: Mapping[str, Any],
    reason: str = "",
) -> MappingDecision:
    if kind not in DecisionKind.values:
        raise ValueError(f"unknown decision kind {kind!r}")
    found: MappingDecision | None = MappingDecision.objects.filter(
        batch=batch, kind=kind, source_key=source_key, deleted_at__isnull=True
    ).first()
    if found is None:
        made: MappingDecision = MappingDecision.objects.create(
            organisation_id=batch.organisation_id,
            batch=batch,
            kind=kind,
            source_key=source_key,
            suggestion=dict(suggestion),
            reason=reason,
        )
        return made
    if found.suggestion == dict(suggestion) and found.reason == reason:
        return found
    if found.suggestion != dict(suggestion) and found.is_decided:
        found.decision, found.final, found.decided_by, found.decided_at = (
            Decision.PENDING,
            {},
            None,
            None,
        )
    found.suggestion, found.reason = dict(suggestion), reason
    found.save()
    return found


def decide(
    decision: MappingDecision,
    action: str,
    *,
    final: Mapping[str, Any] | None = None,
    user: Any = None,
) -> MappingDecision:
    if action not in ACTIONS:
        raise ValidationError(
            _("Choose accept, change or skip."), code="xero_import.decision.action_invalid"
        )
    if action == Decision.CHANGED and not final:
        raise ValidationError(
            _("Say what to use instead of the suggestion."),
            code="xero_import.decision.final_required",
        )
    decision.decision = action
    decision.final = (
        dict(decision.suggestion)
        if action == Decision.ACCEPTED
        else (dict(final or {}) if action == Decision.CHANGED else {})
    )
    decision.decided_by = user if getattr(user, "pk", None) else None
    decision.decided_at = timezone.now()
    decision.save()
    return decision


def final_values(decision: MappingDecision) -> dict[str, Any] | None:
    if decision.decision in (Decision.ACCEPTED, Decision.CHANGED):
        return dict(decision.final)
    return None
