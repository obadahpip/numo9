"""``SelfServiceScope`` — worker-bound filtering for every self-service endpoint (M-06-T02).

Every view of the self-service namespace (``/api/v1/o/<org>/me/…``, M-06-T03) mixes this in. It
resolves **the signed-in person's own worker** in the organisation of the URL through the explicit
link (``numo9.people.worker_users``, never an email match) and filters every queryset by it:

- ``self_link(request)`` / ``self_worker(request)`` — the link / worker, cached on the request;
  a person without a live link gets **404** ``self_service.not_linked`` (with the explanation
  that HR links or invites them from the employee record);
- ``scoped(request, queryset, field=None)`` — the rows whose ``field`` (``self_field`` of the view
  by default: ``"worker"``, ``"line__worker"``…) is the person's worker; views over rows owned by
  a **user** (expense claims, time entries) set ``self_owner = "user"`` and the field then points
  at the user (``"claimant"``, ``"user"``) — the linked user, who is the signed-in person;
- ``own(request, queryset, public_id, field=None)`` — one row of the scoped queryset; any other id
  — another worker's, another organisation's, made up — is the same **404**
  ``self_service.not_found`` ("ID guessing on stub URLs → 404", M-06 card).

**Access by employment** (``access(worker)``, M-06 card: "terminated employees keep access to
slips/stubs for configured period"):

- ``full`` — draft (onboarding), active, on leave: everything;
- ``read_only`` — terminated, until the last day + the organisation's
  ``terminated_access_days`` (default 90): only views with ``allow_terminated = True`` (pay stubs,
  slips, the home summary) and only reads; anything else is **403** ``self_service.ended`` naming
  the last day and the end of access;
- ``none`` — after that (or an archived worker): **403** ``self_service.ended`` everywhere.

The check runs in ``initial()``, after authentication, the permission declaration
(``organisation.profile.view`` — every member) and the feature key; the queryset filter is the
second wall, so a view that forgot ``own()`` still can't read another worker's rows from a scoped
queryset. Being HR or payroll widens nothing here: they use the organisation's screens.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, TypeVar

from django.db.models import Model, QuerySet
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.permissions import SAFE_METHODS
from rest_framework.request import Request

from numo9.i18n.errors import api_error, define

from . import worker_users
from .models import Worker, WorkerStatus
from .selfservice_models import WorkerUser

M = TypeVar("M", bound=Model)

FULL, READ_ONLY, NONE = "full", "read_only", "none"

NOT_LINKED = define(
    "self_service.not_linked",
    _(
        "Your sign-in isn't linked to an employee record in this organisation yet. Ask HR to "
        "invite you to self-service from your employee record."
    ),
    status.HTTP_404_NOT_FOUND,
)
NOT_FOUND = define(
    "self_service.not_found",
    _("There's nothing with this id among your own records."),
    status.HTTP_404_NOT_FOUND,
)
ENDED = define(
    "self_service.ended",
    _(
        "Your employment ended on %(last_day)s. Your pay stubs and tax slips stay available "
        "until %(until)s; other self-service actions are closed."
    ),
    status.HTTP_403_FORBIDDEN,
)
CLOSED = define(
    "self_service.closed",
    _("Self-service access for this employee record has ended. Ask HR for copies."),
    status.HTTP_403_FORBIDDEN,
)

_CACHE = "_numo9_self_service_link"


def access_until(worker: Worker) -> dt.date | None:
    """The last day a terminated worker reads stubs and slips (None: not terminated)."""
    if worker.status != WorkerStatus.TERMINATED:
        return None
    last_day = worker.termination_date or timezone.localdate()
    days = worker_users.settings_for(worker.organisation).terminated_access_days
    return last_day + dt.timedelta(days=days)


def access(worker: Worker, today: dt.date | None = None) -> str:
    """``full`` / ``read_only`` / ``none`` (module docstring)."""
    if worker.deleted_at is not None:
        return NONE
    until = access_until(worker)
    if until is None:
        return FULL
    return READ_ONLY if (today or timezone.localdate()) <= until else NONE


class SelfServiceScope:
    """Mixin for self-service API views (module docstring)."""

    #: Path from the view's rows to the worker (``self_owner = "worker"``) or to the user.
    self_field: str = "worker"
    #: ``"worker"`` — rows of a worker; ``"user"`` — rows owned by a user (claims, time).
    self_owner: str = "worker"
    #: Terminated employees within their access window may read this view (stubs, slips, home).
    allow_terminated: bool = False

    # -- resolution ---------------------------------------------------------------------------
    def self_link(self, request: Request) -> WorkerUser:
        cached = getattr(request, _CACHE, None)
        if cached is not None:
            return cached  # type: ignore[no-any-return]
        row = worker_users.link_of(request.user)
        if row is None:
            raise api_error(NOT_LINKED)
        setattr(request, _CACHE, row)
        return row

    def self_worker(self, request: Request) -> Worker:
        worker: Worker = self.self_link(request).worker
        return worker

    def self_access(self, request: Request) -> str:
        return access(self.self_worker(request))

    def check_self_access(self, request: Request) -> None:
        worker = self.self_worker(request)
        level = access(worker)
        if level == FULL:
            return
        until = access_until(worker)
        if level == READ_ONLY and self.allow_terminated and request.method in SAFE_METHODS:
            return
        if level == READ_ONLY and until is not None:
            raise api_error(
                ENDED,
                last_day=(worker.termination_date or until).isoformat(),
                until=until.isoformat(),
            )
        raise api_error(CLOSED)

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        super().initial(request, *args, **kwargs)  # type: ignore[misc]
        method = (request.method or "GET").lower()
        if method not in getattr(self, "http_method_names", ()) or not hasattr(self, method):
            return  # DRF answers 405 for a verb the view doesn't have (reveals nothing)
        self.check_self_access(request)

    # -- filtering ----------------------------------------------------------------------------
    def owner_value(self, request: Request, owner: str | None = None) -> Any:
        row = self.self_link(request)
        return row.user if (owner or self.self_owner) == "user" else row.worker

    def scoped(
        self,
        request: Request,
        queryset: QuerySet[M],
        field: str | None = None,
        owner: str | None = None,
    ) -> QuerySet[M]:
        """``owner`` (``"worker"`` / ``"user"``) overrides the view's ``self_owner`` for rows of
        another kind (the home summary reads claims and time entries, owned by the user)."""
        value = self.owner_value(request, owner)
        return queryset.filter(**{field or self.self_field: value})

    def own(
        self,
        request: Request,
        queryset: QuerySet[M],
        public_id: Any,
        field: str | None = None,
        owner: str | None = None,
    ) -> M:
        found = self.scoped(request, queryset, field, owner).filter(public_id=public_id).first()
        if found is None:
            raise api_error(NOT_FOUND)
        return found


__all__ = [
    "CLOSED",
    "ENDED",
    "FULL",
    "NONE",
    "NOT_FOUND",
    "NOT_LINKED",
    "READ_ONLY",
    "SelfServiceScope",
    "access",
    "access_until",
]
