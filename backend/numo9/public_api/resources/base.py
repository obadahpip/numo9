"""Shared pieces of the public resources (W-01-T12): object lookup, money and the OpenAPI helpers
for pages and list parameters."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db.models import QuerySet
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, inline_serializer
from rest_framework import serializers
from rest_framework.exceptions import NotFound

_PAGES: dict[str, Any] = {}


def one(rows: QuerySet[Any], public_id: Any) -> Any:
    """The row with this public id among ``rows`` (already the organisation's), else 404."""
    found = rows.filter(public_id=public_id).first()
    if found is None:
        raise NotFound
    return found


def etag_of(row: Any) -> str:
    """A strong ETag from the row's change time (records without a revision ``version``)."""
    return f'"t{int(row.updated_at.timestamp() * 1_000_000)}"'


def check_if_match(request: Any, current: str, required: bool = False) -> None:
    """``If-Match`` (ADR-0019): absent → fine unless ``required`` (428); ``*`` matches anything;
    otherwise one of the listed tags must equal the current ETag, else 412."""
    from ..errors import PRECONDITION_FAILED, PRECONDITION_REQUIRED, catalogue_error

    header = request.headers.get("If-Match")
    if header is None:
        if required:
            raise catalogue_error(PRECONDITION_REQUIRED)
        return
    tags = {t.strip().removeprefix("W/") for t in header.split(",") if t.strip()}
    if "*" in tags or current in tags:
        return
    error = catalogue_error(PRECONDITION_FAILED)
    error.extra = {"etag": current}
    raise error


def with_etag(response: Any, tag: str) -> Any:
    response["ETag"] = tag
    return response


def money(value: Any) -> str | None:
    return None if value is None else f"{Decimal(value):.2f}"


def rate(value: Any) -> str | None:
    return None if value is None else f"{Decimal(value).normalize():f}"


def page_of(serializer: type[serializers.Serializer[Any]], name: str) -> Any:
    """The documented page body ``{data: [...], has_more, next_cursor}`` of a list."""
    if name not in _PAGES:
        _PAGES[name] = inline_serializer(
            name=f"{name}Page",
            fields={
                "data": serializer(many=True),
                "has_more": serializers.BooleanField(),
                "next_cursor": serializers.CharField(allow_null=True),
            },
        )
    return _PAGES[name]


def list_parameters(
    statuses: list[str] | None = None, contact: bool = False, updated: bool = True
) -> list[OpenApiParameter]:
    params = [
        OpenApiParameter("limit", int, description="1–200, default 50"),
        OpenApiParameter("cursor", str, description="next_cursor of the previous page"),
    ]
    if updated:
        params.append(
            OpenApiParameter(
                "updated_since", OpenApiTypes.DATETIME, description="Rows changed at or after"
            )
        )
    if statuses:
        params.append(OpenApiParameter("status", str, enum=statuses))
    if contact:
        params.append(OpenApiParameter("contact_id", OpenApiTypes.UUID))
    return params


class Ref(serializers.Serializer[Any]):
    """A reference to another record: its id and a label."""

    id = serializers.UUIDField()
    name = serializers.CharField()
