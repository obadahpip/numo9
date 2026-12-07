"""Shared pieces of the document resources (invoices, bills, credit notes): the line body and
service refusals as problem+json (W-01-T16)."""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.contacts.api import drf_errors

from ..errors import problem_response
from .base import money


class DocumentLineSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    position = serializers.IntegerField()
    item_id = serializers.UUIDField(allow_null=True)
    description = serializers.CharField(allow_blank=True)
    quantity = serializers.CharField()
    unit_price = serializers.CharField()
    account_id = serializers.UUIDField(allow_null=True)
    tax_code = serializers.CharField(allow_blank=True)
    tracking = serializers.DictField(child=serializers.CharField())
    net = serializers.CharField()
    tax_amount = serializers.CharField()
    amount = serializers.CharField()


def _uuid(obj: Any) -> str | None:
    return str(obj.public_id) if obj is not None else None


def document_line(line: Any) -> dict[str, Any]:
    return {
        "id": str(line.public_id),
        "position": line.position,
        "item_id": _uuid(line.item),
        "description": line.description,
        "quantity": f"{line.quantity:.4f}",
        "unit_price": f"{line.unit_price:.4f}",
        "account_id": _uuid(line.account),
        "tax_code": line.tax_code.code if line.tax_code is not None else "",
        "tracking": dict(line.tracking or {}),
        "net": money(line.net),
        "tax_amount": money(line.tax_amount),
        "amount": money(line.amount),
    }


def refusal(request: Request, error: Exception) -> Response:
    """A service refusal (``LedgerError`` and friends) as problem+json with its own code; field
    errors become a validation problem."""
    from numo9.ledger.models import LedgerError

    if isinstance(error, DjangoValidationError) and not isinstance(error, LedgerError):
        raise drf_errors(error)
    messages = getattr(error, "messages", None) or [str(error)]
    code = getattr(error, "code", None) or "invalid"
    status = int(
        getattr(error, "http_status", 0)
        or getattr(error, "status_code", 0)
        or (409 if code == "lock.violation" else 400)
    )
    extra: dict[str, Any] = {}
    params = getattr(error, "data", None) or getattr(error, "params", None)
    if isinstance(params, dict):
        extra["params"] = {k: str(v) for k, v in params.items()}
    return problem_response(status, code, " ".join(str(m) for m in messages), request, **extra)
