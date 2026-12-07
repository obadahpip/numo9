"""Shared plumbing of the practice-management API (``/api/v1/practice/…``, O-01-T07, O-02-T11).

- ``practice_for(request, permission)`` — the practice named by the request (``?practice=``,
  body ``practice`` or the practice header; omitted = the user's only practice), of which the user
  is an active member, holding ``permission`` — else 404 (not a member) / 403 (no permission);
- ``owned(model, public_id, request, permission)`` — a practice-owned row by public id, only when
  the user is an active member of its practice: unknown and another practice's rows answer the
  same 404; the row's practice becomes the request's practice context;
- ``refused(field)`` — context manager mapping a service ``ValidationError`` to a 400
  ``{"detail", "code", "field"}`` (field-keyed errors keep their own field);
- ``Conflict`` — a 409 ``{"detail", "code", …}`` (a used service can't be deleted; an engagement
  transition the state machine refuses, O-02).

Not organisation-scoped: ``^api/v1/practice/`` is on the tenant-sweep exempt list; isolation is
proven by ``tests/practice_sweep.py`` (every route, another practice's ids → 404).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, cast

from django.core.exceptions import ValidationError
from django.db import models
from rest_framework import status
from rest_framework.exceptions import APIException, NotFound
from rest_framework.request import Request

from numo9.accounts.models import User
from numo9.i18n import errors
from numo9.i18n.errors import api_error
from numo9.rbac.resolver import has_practice_perm
from numo9.tenancy.models import Practice, PracticeMember
from numo9.workspace.api import resolve_practice


class Refused(APIException):
    """A 400 from a practice rule: the service's message and stable code, and the field."""

    status_code = status.HTTP_400_BAD_REQUEST

    def __init__(self, message: str, code: str, field: str, **extra: Any) -> None:
        super().__init__(detail=message, code=code or "invalid")
        self.extra = {"field": field, **extra}


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT

    def __init__(self, message: str, code: str, **extra: Any) -> None:
        super().__init__(detail=message, code=code)
        self.extra = extra


def _first(error: ValidationError, field: str) -> tuple[str, str, str]:
    if hasattr(error, "error_dict"):
        name, items = next(iter(error.error_dict.items()))
        item = items[0]
        return (item.messages[0], item.code or "invalid", field if name == "__all__" else name)
    return (error.messages[0], error.code or "invalid", field)


@contextmanager
def refused(field: str = "non_field_errors") -> Iterator[None]:
    try:
        yield
    except ValidationError as error:
        message, code, name = _first(error, field)
        raise Refused(message, code, name) from None


def label(permission: Any) -> str:
    text = str(permission.label)
    return text[:1].lower() + text[1:]


def require(request: Request, practice: Practice, permission: Any) -> None:
    if not has_practice_perm(request.user, practice, permission.key):
        raise api_error(errors.PERMISSION_DENIED, action=label(permission))


def data(request: Request) -> dict[str, Any]:
    return request.data if isinstance(request.data, dict) else {}


def practice_for(request: Request, permission: Any) -> Practice:
    given = data(request).get("practice") if request.method not in ("GET", "HEAD") else None
    practice = resolve_practice(request, str(given) if given else None)
    require(request, practice, permission)
    return practice


def parse_uuid(value: Any) -> uuid.UUID:
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        raise NotFound from None


def is_member(user: Any, practice_id: int) -> bool:
    return PracticeMember.objects.filter(
        practice_id=practice_id, user=cast(User, user), suspended_at__isnull=True
    ).exists()


def owned[M: models.Model](
    model: type[M], public_id: Any, request: Request, permission: Any, **filters: Any
) -> M:
    manager = cast(Any, model)._base_manager
    row = (
        manager.filter(public_id=parse_uuid(public_id), deleted_at__isnull=True, **filters)
        .select_related("practice")
        .first()
    )
    if row is None or not is_member(request.user, row.practice_id):
        raise NotFound  # unknown, or another practice's row: the same answer
    require(request, row.practice, permission)
    return cast(M, row)
