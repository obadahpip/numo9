"""OpenAPI 3.1 document of the public API (W-01-T12 serves it for the contract tests; T30 adds
examples, error schemas and the webhook payloads).

``public_schema()`` generates the document from the public routes only, with drf-spectacular
under public settings (OpenAPI 3.1, the API's title and version, bearer security); it is served
at ``GET /api/public/v1/openapi.json`` without a credential. The internal schema
(``/api/schema/``) leaves the public routes out (``exclude_public_paths``).
"""

from __future__ import annotations

from typing import Any

from django.urls import include, path
from drf_spectacular.generators import SchemaGenerator
from drf_spectacular.settings import patched_settings

from .views import API_VERSION

PREFIX = "/api/public/"

DESCRIPTION = (
    "Numo9 public API v1: the organisation's books — contacts, items, invoices (with revisions), "
    "bills, payments, journals, bank transactions, tax, payroll summaries, stock and reports — "
    "for integrations and Numo9's own apps. Authenticate with an API key or an OAuth 2.0 access "
    "token (Authorization: Bearer …). Errors are RFC 9457 problem+json. See /developers."
)

PUBLIC_SETTINGS: dict[str, Any] = {
    "TITLE": "Numo9 public API",
    "DESCRIPTION": DESCRIPTION,
    "VERSION": f"{API_VERSION}.0.0",
    "OAS_VERSION": "3.1.0",
    "COMPONENT_SPLIT_REQUEST": True,
    "PREPROCESSING_HOOKS": [],
    "POSTPROCESSING_HOOKS": [
        "drf_spectacular.hooks.postprocess_schema_enums",
        "numo9.public_api.openapi.add_problem_responses",
    ],
    "SCHEMA_PATH_PREFIX": r"/api/public/v1",
    "SERVERS": [{"url": "/", "description": "This Numo9 server"}],
    "TAGS": [
        {"name": "Credential"},
        {"name": "Organisation"},
        {"name": "Accounting"},
        {"name": "Tax"},
    ],
}


PROBLEM_SCHEMA: dict[str, Any] = {
    "type": "object",
    "description": "RFC 9457 problem details. `code` is stable; extension members depend on it.",
    "properties": {
        "type": {"type": "string", "format": "uri"},
        "title": {"type": "string"},
        "status": {"type": "integer"},
        "detail": {"type": "string"},
        "instance": {"type": "string"},
        "code": {"type": "string"},
        "errors": {
            "type": "object",
            "additionalProperties": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"code": {"type": "string"}, "message": {"type": "string"}},
                    "required": ["code", "message"],
                },
            },
        },
        "retry_after": {"type": ["integer", "null"]},
    },
    "required": ["type", "title", "status", "detail", "code"],
    "additionalProperties": True,
}

#: Errors any operation that needs a credential can answer (ADR-0019).
COMMON_ERRORS: dict[str, str] = {
    "400": "Invalid request (validation_failed, malformed_request, invalid_cursor, …)",
    "401": "Missing, invalid, revoked or expired credential (unauthenticated)",
    "402": "Product not in the organisation's package, or the organisation is read-only",
    "403": "Scope missing, or (OAuth for a person) the person lacks the permission",
    "404": "Not found, or not visible to this credential",
    "429": "Rate limit reached (rate_limited); see Retry-After",
}
WRITE_ERRORS: dict[str, str] = {
    "409": "Conflict (idempotency_in_progress, a state that refuses the change, …)",
    "412": "If-Match doesn't match the current ETag (precondition_failed)",
    "422": "Idempotency-Key reused with another request (idempotency_key_reused)",
    "428": "If-Match required (precondition_required)",
}


def _problem_response(description: str) -> dict[str, Any]:
    return {
        "description": description,
        "content": {
            "application/problem+json": {"schema": {"$ref": "#/components/schemas/Problem"}}
        },
    }


def add_problem_responses(result: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    """Postprocessing hook: the Problem component and the documented error responses of every
    operation (plus the write errors on POST / PUT / PATCH / DELETE)."""
    result.setdefault("components", {}).setdefault("schemas", {})["Problem"] = PROBLEM_SCHEMA
    for item in result.get("paths", {}).values():
        for method, operation in item.items():
            if not isinstance(operation, dict) or "responses" not in operation:
                continue
            errors = dict(COMMON_ERRORS)
            if method in ("post", "put", "patch", "delete"):
                errors.update(WRITE_ERRORS)
            for status_code, description in errors.items():
                operation["responses"].setdefault(status_code, _problem_response(description))
    return result


def exclude_public_paths(endpoints: list[Any], **kwargs: Any) -> list[Any]:
    """Preprocessing hook of the internal schema: the public routes have their own document."""
    return [e for e in endpoints if not str(e[0]).startswith(PREFIX)]


def public_schema() -> dict[str, Any]:
    patterns = [path("api/public/v1/", include("numo9.public_api.urls"))]
    with patched_settings(PUBLIC_SETTINGS):
        generator = SchemaGenerator(  # type: ignore[no-untyped-call]
            patterns=patterns, api_version=f"{API_VERSION}.0.0"
        )
        schema: dict[str, Any] = generator.get_schema(  # type: ignore[no-untyped-call]
            request=None, public=True
        )
    return schema
