"""“On behalf of practice X” attribution (N-10-T04).

Practice staff work inside a client organisation through the practice's assignment (A-01). Every
change they make there is recorded **on behalf of** that practice:

- ``acting_for(user, organisation)`` — the practice a user acts for in an organisation: none when
  they are a member of the organisation themselves (they act as themselves); otherwise the
  acting practice (``acting_practice()``, else the request's — ``X-Numo9-Practice`` or derived,
  A-01-T03 — as services may re-enter ``org_context(org)`` without it) when they are an active
  member of it and it is actively assigned to the organisation, else their only such practice
  (none when ambiguous).
- ``attribute(event)`` — the audit service's ``BEFORE_SEAL`` hook: an organisation event written
  by such a user (actor kind ``user``) gets ``practice`` set, ``meta["on_behalf_of"] = {"id",
  "name"}`` and the actor label "Name (email) — on behalf of <practice>" (kept as it was then,
  sealed into the hash chain). System events, impersonation and organisation members are left as
  they are.

Pay-run approval steps (N-02) store the practice the same way (``PayRunApproval.practice``), so
the approval history says who acted for which practice.
"""

from __future__ import annotations

from typing import Any

from numo9.tenancy.context import acting_practice
from numo9.tenancy.models import OrganisationMember, Practice

ON_BEHALF = "on_behalf_of"


def acting_for(user: Any, organisation: Any) -> Practice | None:
    """The practice ``user`` acts for in ``organisation`` (module docstring), or ``None``."""
    if user is None or not getattr(user, "is_authenticated", False) or organisation is None:
        return None
    org_id = getattr(organisation, "pk", organisation)
    if OrganisationMember.objects.filter(user=user, organisation_id=org_id).exists():
        return None
    serving = Practice.objects.filter(
        assignments__organisation_id=org_id,
        assignments__active=True,
        members__user=user,
        members__suspended_at__isnull=True,
    ).distinct()
    acting = acting_practice()
    if acting is None:  # a service re-entered org_context(org) without the practice
        from .context import current_request

        acting = getattr(current_request(), "acting_practice", None)
    if acting is not None and serving.filter(pk=acting.pk).exists():
        return acting
    found = list(serving.order_by("pk")[:2])
    return found[0] if len(found) == 1 else None


def on_behalf_label(label: str, practice: Practice) -> str:
    return f"{label} — on behalf of {practice.name}"[:300]


def practice_ref(practice: Practice) -> dict[str, str]:
    return {"id": str(practice.public_id), "name": practice.name}


def attribute(event: Any) -> None:
    """``BEFORE_SEAL`` hook of the audit service (module docstring)."""
    from .models import ActorKind

    if (
        event.organisation_id is None
        or event.practice_id is not None
        or event.actor_user_id is None
        or event.actor_kind != ActorKind.USER
    ):
        return
    practice = acting_for(event.actor_user, event.organisation_id)
    if practice is None:
        return
    event.practice = practice
    event.meta = {**(event.meta or {}), ON_BEHALF: practice_ref(practice)}
    event.actor_label = on_behalf_label(event.actor_label, practice)


def register() -> None:
    from .service import BEFORE_SEAL

    if attribute not in BEFORE_SEAL:
        BEFORE_SEAL.append(attribute)
