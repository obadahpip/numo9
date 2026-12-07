""" "View as client" for practice staff (O-05-T16).

A member of a practice that serves the organisation (``messages.practice_side`` rules: practice
member, may work on the organisation — assigned staff, practice admins, active assignment) may
open the organisation's portal **as the client**, read-only:

- ``start(request, organisation)`` — puts ``{org public id: practice public id}`` in the person's
  session (``SESSION_KEY``) and writes the audit event ``portal.view_as.started``; the practice
  is the one the request acts for (``X-Numo9-Practice`` / the single serving practice);
- ``stop(request, organisation)`` — removes it, audit ``portal.view_as.ended``;
- ``resolve(request, organisation)`` — registered in ``access.EXTRA_ACCESS``: the portal access of
  an active view-as (``view_as=True``, the practice), re-checked on every request — a revoked
  assignment ends it;
- ``ViewAsReadOnlyMiddleware`` — while the flag is on for an organisation, **every unsafe request
  to that organisation's API** (``/api/v1/o/<org>/…``: POST, PUT, PATCH, DELETE) is refused with
  403 ``portal.view_as.read_only`` and the audit event ``portal.view_as.write_blocked`` (method,
  path) — except ending the view itself.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.utils.translation import gettext as _

from numo9.tenancy.context import acting_practice
from numo9.tenancy.models import Organisation, Practice, PracticeMember

from .access import PortalAccess

SESSION_KEY = "numo9_portal_view_as"
UNSAFE = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _flags(request: Any) -> dict[str, str]:
    session = getattr(request, "session", None)
    if session is None:
        return {}
    found = session.get(SESSION_KEY) or {}
    return dict(found) if isinstance(found, dict) else {}


def serving_practice(user: Any, organisation: Organisation) -> Practice | None:
    """The practice ``user`` may view the organisation's portal for, or ``None``."""
    from numo9.practice.engagements import may_work_on

    if not getattr(user, "is_authenticated", False):
        return None
    candidates = [acting_practice()] if acting_practice() is not None else []
    if not candidates:
        candidates = list(
            Practice.objects.filter(
                assignments__organisation=organisation,
                assignments__active=True,
                members__user=user,
                members__suspended_at__isnull=True,
            ).distinct()
        )
    for practice in candidates:
        if practice is None:
            continue
        member = PracticeMember.objects.filter(
            practice=practice, user=user, suspended_at__isnull=True
        ).exists()
        if member and may_work_on(practice, user, organisation):
            return practice
    return None


def resolve(request: Any, organisation: Organisation) -> PortalAccess | None:
    practice_id = _flags(request).get(str(organisation.public_id))
    if not practice_id:
        return None
    practice = serving_practice(request.user, organisation)
    if practice is None or str(practice.public_id) != practice_id:
        return None
    return PortalAccess(
        organisation=organisation,
        user=request.user,
        role=None,
        view_as=True,
        practice=practice,
    )


def active_for(request: Any, organisation_id: str) -> bool:
    return organisation_id in _flags(request)


def start(request: Any, organisation: Organisation) -> Practice | None:
    from numo9.audit.service import record

    practice = serving_practice(request.user, organisation)
    if practice is None:
        return None
    flags = _flags(request)
    flags[str(organisation.public_id)] = str(practice.public_id)
    request.session[SESSION_KEY] = flags
    record(
        "portal.view_as.started",
        obj=organisation,
        organisation=organisation,
        changes={"practice": [None, practice.name]},
        actor=request.user,
    )
    return practice


def stop(request: Any, organisation: Organisation) -> bool:
    from numo9.audit.service import record

    flags = _flags(request)
    if flags.pop(str(organisation.public_id), None) is None:
        return False
    request.session[SESSION_KEY] = flags
    record(
        "portal.view_as.ended",
        obj=organisation,
        organisation=organisation,
        changes={},
        actor=request.user,
    )
    return True


def _view_as_path(path: str, organisation_id: str) -> bool:
    return path.rstrip("/") == f"/api/v1/o/{organisation_id}/portal/view-as"


class ViewAsReadOnlyMiddleware:
    """Refuses writes to an organisation while its portal is viewed as the client (module
    docstring). Install after ``TenantContextMiddleware`` (the audit event names the
    organisation)."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if request.method in UNSAFE and _flags(request):
            from numo9.tenancy.context import current_org

            organisation = current_org()
            if (
                organisation is not None
                and request.path_info.startswith("/api/")
                and active_for(request, str(organisation.public_id))
                and not _view_as_path(request.path_info, str(organisation.public_id))
            ):
                return self._refuse(request, organisation)
        return self.get_response(request)

    def _refuse(self, request: HttpRequest, organisation: Organisation) -> HttpResponse:
        from numo9.audit.service import record

        record(
            "portal.view_as.write_blocked",
            obj=organisation,
            organisation=organisation,
            changes={"method": [None, request.method], "path": [None, request.path_info]},
            actor=request.user,
        )
        return JsonResponse(
            {
                "detail": _(
                    "You're viewing the portal as the client: it's read-only. Exit the view to "
                    "make changes."
                ),
                "code": "portal.view_as.read_only",
            },
            status=403,
        )


def register() -> None:
    from .access import EXTRA_ACCESS

    if resolve not in EXTRA_ACCESS:
        EXTRA_ACCESS.append(resolve)
