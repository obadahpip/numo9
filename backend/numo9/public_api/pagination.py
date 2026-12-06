"""Cursor pagination and the shared list filters of the public API (W-01-T11, ADR-0019).

Every list endpoint answers

    {"data": [...], "has_more": true, "next_cursor": "<opaque>"}

and accepts:

- ``limit`` — 1–200 (default 50);
- ``cursor`` — the ``next_cursor`` of the previous page (opaque, signed: a tampered or foreign
  cursor is a 400 ``invalid_cursor``; a cursor only fits the list and filters it came from);
- ``updated_since`` — ISO 8601 date or date-time: rows changed at or after it (sync clients);
- ``status`` — one of the resource's statuses;
- ``contact_id`` — the contact's id (resources that have one).

**Keyset, not offset**: rows are ordered by their primary key (insertion order) — or, with
``updated_since``, by (``updated_at``, primary key) — and a page starts strictly after the last
row of the previous one. A row inserted or deleted while a client pages never makes it skip or
repeat another row; new rows appear on later pages.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from django.core import signing
from django.db.models import Q, QuerySet
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.i18n.errors import define

from .errors import catalogue_error

DEFAULT_LIMIT, MAX_LIMIT = 50, 200
SALT = "numo9.public_api.cursor"

INVALID_CURSOR = define(
    "public_api.invalid_cursor",
    gettext_lazy(
        "This cursor isn't valid for this list. Start again without a cursor, or use the "
        "next_cursor of the previous page with the same filters."
    ),
)


def _field_error(field: str, message: str, code: str = "invalid") -> ValidationError:
    return ValidationError({field: [serializers.ErrorDetail(message, code=code)]})


def parse_limit(params: Any) -> int:
    raw = params.get("limit")
    if raw in (None, ""):
        return DEFAULT_LIMIT
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise _field_error("limit", _("Use a whole number from 1 to 200.")) from None
    if not 1 <= value <= MAX_LIMIT:
        raise _field_error("limit", _("Use a whole number from 1 to 200."))
    return value


def parse_moment(params: Any, name: str) -> dt.datetime | None:
    raw = (params.get(name) or "").strip()
    if not raw:
        return None
    try:
        moment = parse_datetime(raw.replace(" ", "+"))
    except ValueError:
        moment = None
    if moment is None:
        try:
            day = parse_date(raw)
        except ValueError:
            day = None
        if day is not None:
            moment = dt.datetime.combine(day, dt.time.min)
    if moment is None:
        raise _field_error(name, _("Use an ISO 8601 date or date-time, e.g. 2026-12-01T00:00:00Z."))
    if timezone.is_naive(moment):
        moment = timezone.make_aware(moment, dt.UTC)
    try:  # to UTC here: PostgreSQL refuses offsets beyond ±15:59 and odd far dates
        moment = moment.astimezone(dt.UTC)
    except (OverflowError, ValueError):
        raise _field_error(
            name, _("Use an ISO 8601 date or date-time, e.g. 2026-12-01T00:00:00Z.")
        ) from None
    if (
        not dt.datetime(1900, 1, 1, tzinfo=dt.UTC)
        <= moment
        <= dt.datetime(9000, 1, 1, tzinfo=dt.UTC)
    ):
        raise _field_error(name, _("Use an ISO 8601 date or date-time, e.g. 2026-12-01T00:00:00Z."))
    return moment


def parse_uuid(params: Any, name: str) -> uuid.UUID | None:
    raw = (params.get(name) or "").strip()
    if not raw:
        return None
    try:
        return uuid.UUID(raw)
    except ValueError:
        raise _field_error(name, _("Use the record's id (a UUID).")) from None


@dataclass(frozen=True)
class Filters:
    """The list filters a resource supports (ADR-0019 shared conventions)."""

    #: ``status`` value → a Q (or a field name: ``status=<value>`` on that field).
    statuses: dict[str, Q] | None = None
    #: The lookup of the contact's public id (``contact__public_id``), or None.
    contact: str | None = None
    #: Field holding the change time for ``updated_since``.
    updated: str = "updated_at"

    def apply(self, request: Request, rows: QuerySet[Any]) -> tuple[QuerySet[Any], dict[str, Any]]:
        params = request.query_params
        applied: dict[str, Any] = {}
        since = parse_moment(params, "updated_since")
        if since is not None:
            rows = rows.filter(**{f"{self.updated}__gte": since})
            applied["updated_since"] = since.isoformat()
        status = (params.get("status") or "").strip()
        if status:
            if not self.statuses or status not in self.statuses:
                allowed = ", ".join(sorted(self.statuses or {})) or "—"
                raise _field_error(
                    "status", _("Unknown status. Use one of: %(allowed)s.") % {"allowed": allowed}
                )
            rows = rows.filter(self.statuses[status])
            applied["status"] = status
        if self.contact:
            contact = parse_uuid(params, "contact_id")
            if contact is not None:
                rows = rows.filter(**{self.contact: contact})
                applied["contact_id"] = str(contact)
        elif params.get("contact_id"):
            raise _field_error("contact_id", _("This list can't be filtered by contact."))
        return rows, applied


def paginate(
    request: Request,
    rows: QuerySet[Any],
    serialize: Callable[[Any], dict[str, Any]],
    filters: Filters | None = None,
    extra_filters: dict[str, Any] | None = None,
) -> Response:
    """One page of ``rows`` (already limited to the organisation), filters applied."""
    applied: dict[str, Any] = dict(extra_filters or {})
    if filters is not None:
        rows, more = filters.apply(request, rows)
        applied.update(more)
    by_update = "updated_since" in applied
    updated = filters.updated if filters is not None else "updated_at"
    order: tuple[str, ...] = (updated, "pk") if by_update else ("pk",)
    limit = parse_limit(request.query_params)
    cursor = request.query_params.get("cursor")
    if cursor:
        position = _decode(cursor, applied)
        if by_update:
            moment = dt.datetime.fromisoformat(position[0])
            rows = rows.filter(
                Q(**{f"{updated}__gt": moment}) | Q(**{updated: moment, "pk__gt": position[1]})
            )
        else:
            rows = rows.filter(pk__gt=position[0])
    page = list(rows.order_by(*order)[: limit + 1])
    has_more = len(page) > limit
    page = page[:limit]
    next_cursor = None
    if has_more and page:
        last = page[-1]
        position_out: list[Any] = (
            [getattr(last, updated).isoformat(), last.pk] if by_update else [last.pk]
        )
        next_cursor = signing.dumps({"p": position_out, "f": applied}, salt=SALT, compress=True)
    return Response(
        {"data": [serialize(row) for row in page], "has_more": has_more, "next_cursor": next_cursor}
    )


def _decode(cursor: str, applied: dict[str, Any]) -> list[Any]:
    try:
        payload = signing.loads(cursor, salt=SALT)
    except signing.BadSignature:
        raise catalogue_error(INVALID_CURSOR) from None
    if not isinstance(payload, dict) or payload.get("f") != applied:
        raise catalogue_error(INVALID_CURSOR)
    position = payload.get("p")
    if not isinstance(position, list) or not position:
        raise catalogue_error(INVALID_CURSOR)
    return position


def statuses(field: str, values: Iterable[str]) -> dict[str, Q]:
    """``status=<value>`` on one field, for the values given."""
    return {value: Q(**{field: value}) for value in values}
