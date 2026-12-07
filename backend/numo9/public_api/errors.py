"""Errors of the public API (W-01-T03, ADR-0019 § Errors).

Every error of ``/api/public/v1`` is an RFC 9457 ``application/problem+json`` body:

    {"type": "https://numo9.ca/problems/scope_missing", "title": "Forbidden", "status": 403,
     "detail": "<message in the request's language>", "instance": "urn:numo9:request:<id>",
     "code": "scope_missing", ...extension members}

``code`` is stable. Errors defined here are catalogue errors ``public_api.<code>`` (A-10-T14) and
are published without the prefix; errors raised by the services the API reuses keep their own
dotted code (``sales.revision.conflict``); DRF's own exceptions map to the short codes of
``DRF_CODES``. Validation errors carry ``errors: {"<field>": [{"code", "message"}]}``.
"""

from __future__ import annotations

import http
import logging
from typing import Any

from django.http import Http404
from django.utils.translation import gettext_lazy as _
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from numo9.i18n.errors import CatalogueError, define

logger = logging.getLogger("numo9.public_api")

PROBLEM_TYPE = "application/problem+json"
TYPE_BASE = "https://numo9.ca/problems/"
PREFIX = "public_api."

NOT_FOUND = define(
    "public_api.not_found",
    _("This resource doesn't exist, or the credential you used can't see it."),
    status.HTTP_404_NOT_FOUND,
)
UNAUTHENTICATED = define(
    "public_api.unauthenticated",
    _(
        "Send a valid API key or OAuth access token in the Authorization header "
        "(Authorization: Bearer …). Revoked and expired credentials no longer work."
    ),
    status.HTTP_401_UNAUTHORIZED,
)
SCOPE_MISSING = define(
    "public_api.scope_missing",
    _(
        "This credential doesn't have the %(scope)s scope. An administrator can add it in "
        "Settings › Developers."
    ),
    status.HTTP_403_FORBIDDEN,
)
PRODUCT_NOT_IN_PACKAGE = define(
    "public_api.product_not_in_package",
    _("This organisation's package does not include %(product)s."),
    status.HTTP_402_PAYMENT_REQUIRED,
)
ORGANISATION_READ_ONLY = define(
    "public_api.organisation_read_only",
    _(
        "This organisation is read-only: the API can read and export its data but not change "
        "it. The organisation owner can reactivate the subscription."
    ),
    status.HTTP_402_PAYMENT_REQUIRED,
)
PRECONDITION_FAILED = define(
    "public_api.precondition_failed",
    _(
        "This record changed since you read it: the If-Match header doesn't match its current "
        "ETag. Read it again, apply your change to the new version, and resend."
    ),
    status.HTTP_412_PRECONDITION_FAILED,
)
PRECONDITION_REQUIRED = define(
    "public_api.precondition_required",
    _("Send the record's ETag in an If-Match header, so a change never overwrites another."),
    status.HTTP_428_PRECONDITION_REQUIRED,
)
VALIDATION_FAILED = define(
    "public_api.validation_failed",
    _("Some fields need attention. Each error names the field and what to change."),
)
MALFORMED = define(
    "public_api.malformed_request",
    _("The request body isn't valid JSON. Verify the syntax and the Content-Type header."),
)
RATE_LIMITED = define(
    "public_api.rate_limited",
    _("Too many requests. Wait %(seconds)s seconds, then try again."),
    status.HTTP_429_TOO_MANY_REQUESTS,
)
API_VERSION_SUNSET = define(
    "public_api.api_version_sunset",
    _(
        "Version %(version)s of the API was retired on %(sunset)s. Move to the current version: "
        "see the changelog at /developers/changelog."
    ),
    status.HTTP_410_GONE,
)
SERVER_ERROR = define(
    "public_api.server_error",
    _(
        "Something went wrong on our side and nothing was changed. Try again; if it keeps "
        "happening, contact support with the request ID."
    ),
    status.HTTP_500_INTERNAL_SERVER_ERROR,
)

#: DRF's exception codes → the public codes.
DRF_CODES: dict[str, str] = {
    "not_authenticated": "unauthenticated",
    "authentication_failed": "unauthenticated",
    "not_found": "not_found",
    "permission_denied": "permission_denied",
    "method_not_allowed": "method_not_allowed",
    "not_acceptable": "not_acceptable",
    "unsupported_media_type": "unsupported_media_type",
    "parse_error": "malformed_request",
    "throttled": "rate_limited",
    "invalid": "validation_failed",
}


def public_code(code: str) -> str:
    """``public_api.scope_missing`` → ``scope_missing``; other codes unchanged."""
    if code.startswith(PREFIX):
        return code[len(PREFIX) :]
    return DRF_CODES.get(code, code)


def _instance(request: Any) -> str | None:
    request_id = getattr(getattr(request, "_request", request), "request_id", "")
    return f"urn:numo9:request:{request_id}" if request_id else None


def problem(
    status_code: int, code: str, detail: str, request: Any = None, **extra: Any
) -> dict[str, Any]:
    """The problem+json body (module docstring)."""
    code = public_code(code)
    body: dict[str, Any] = {
        "type": f"{TYPE_BASE}{code}",
        "title": http.HTTPStatus(status_code).phrase,
        "status": status_code,
        "detail": detail,
    }
    instance = _instance(request)
    if instance:
        body["instance"] = instance
    body["code"] = code
    body.update({k: v for k, v in extra.items() if k not in body})
    return body


def problem_response(
    status_code: int, code: str, detail: str, request: Any = None, **extra: Any
) -> Response:
    response = Response(problem(status_code, code, detail, request, **extra), status=status_code)
    response.content_type = PROBLEM_TYPE
    return response


def _field_errors(detail: Any, prefix: str = "") -> dict[str, list[dict[str, str]]]:
    """DRF's nested ``get_full_details()`` flattened to ``{"lines[0].quantity": [...]}``."""
    out: dict[str, list[dict[str, str]]] = {}
    if isinstance(detail, dict):
        if set(detail) == {"message", "code"}:
            return {prefix or "non_field_errors": [detail]}
        for key, value in detail.items():
            if isinstance(key, int):
                name = f"{prefix}[{key}]"
            else:
                name = f"{prefix}.{key}" if prefix else str(key)
            out.update(_field_errors(value, name))
    elif isinstance(detail, list):
        if all(isinstance(i, dict) and set(i) == {"message", "code"} for i in detail):
            out[prefix or "non_field_errors"] = [
                {"code": str(i["code"]), "message": str(i["message"])} for i in detail
            ]
        else:
            for index, value in enumerate(detail):
                out.update(_field_errors(value, f"{prefix}[{index}]"))
    return out


def exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """DRF exception handler of the public views: everything becomes problem+json."""
    request = context.get("request")
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    response = drf_exception_handler(exc, context)
    if response is None or not isinstance(exc, exceptions.APIException):
        return None
    status_code = response.status_code
    extra: dict[str, Any] = {}
    if isinstance(exc, exceptions.ValidationError) and not isinstance(exc.detail, str):
        errors = _field_errors(exc.get_full_details())
        field_codes = {e["code"] for items in errors.values() for e in items}
        top = getattr(exc, "problem_code", None)
        body = problem(
            status_code,
            top or VALIDATION_FAILED.code,
            getattr(exc, "problem_detail", None) or VALIDATION_FAILED.text(),
            request,
            errors=errors,
        )
        if len(field_codes) == 1 and top is None and "." in next(iter(field_codes)):
            body["internal_code"] = next(iter(field_codes))
    else:
        codes = exc.get_codes()
        code = codes if isinstance(codes, str) else "error"
        detail = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
        if isinstance(exc, exceptions.NotFound) and code == "not_found":
            detail = NOT_FOUND.text()
        if isinstance(exc, exceptions.NotAuthenticated | exceptions.AuthenticationFailed):
            detail = UNAUTHENTICATED.text()
        if isinstance(exc, exceptions.ParseError):
            detail = MALFORMED.text()
        if isinstance(exc, exceptions.Throttled):
            extra["retry_after"] = getattr(exc, "wait", None)
        extra_fields = getattr(exc, "extra", None)
        if isinstance(extra_fields, dict):
            extra.update(extra_fields)
        body = problem(status_code, code, str(detail), request, **extra)
    response.data = body
    response.content_type = PROBLEM_TYPE
    return response


def catalogue_error(error: Any, **params: Any) -> CatalogueError:
    """Shortcut: ``raise catalogue_error(SCOPE_MISSING, scope="payroll:read")``."""
    return CatalogueError(error, **params)


def server_error(request: Any) -> Response:
    return problem_response(500, SERVER_ERROR.code, SERVER_ERROR.text(), request)
