"""OpenAPI 3.1 document of the public API (W-01-T12 serves it for the contract tests; T30 adds
examples, error schemas and the webhook payloads).

T30: the ``Problem`` schema with an example per error status on every operation; the OpenAPI 3.1
``webhooks`` section generated from the event catalogue (``events.EVENT_TYPES``) — one operation
per event with the signature headers, the envelope schema (``WebhookEnvelope``) and a typed
``data`` schema per event, each with an example; tags and contact/licence info. The document
lints clean with Spectral's ``spectral:oas`` ruleset (``.spectral.yaml``,
``manage.py public_api_schema`` writes it).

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
        "numo9.public_api.openapi.add_webhooks",
        "numo9.public_api.openapi.add_info",
    ],
    "SCHEMA_PATH_PREFIX": r"/api/public/v1",
    "SERVERS": [{"url": "/", "description": "This Numo9 server"}],
    "TAGS": [
        {"name": "Credential"},
        {"name": "Organisation"},
        {"name": "Accounting"},
        {"name": "Tax"},
        {"name": "Webhooks", "description": "Signed event deliveries to your HTTPS endpoint"},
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


#: One example problem per status (RFC 9457 body as the API sends it).
PROBLEM_EXAMPLES: dict[str, dict[str, Any]] = {
    "400": {"code": "validation_failed", "title": "Invalid request",
            "detail": "Some fields are not valid.",
            "errors": {"date": [{"code": "required", "message": "This field is required."}]}},
    "401": {"code": "unauthenticated", "title": "Unauthenticated",
            "detail": "Missing, invalid, revoked or expired credential."},
    "402": {"code": "product_not_in_package", "title": "Product not in package",
            "detail": "This organisation's package does not include Payroll.",
            "product": "payroll", "packages": [{"code": "complete", "name": "Complete"}]},
    "403": {"code": "scope_missing", "title": "Scope missing",
            "detail": "This credential doesn't have the scope accounting:write."},
    "404": {"code": "not_found", "title": "Not found", "detail": "Not found."},
    "409": {"code": "idempotency_in_progress", "title": "Request in progress",
            "detail": "A request with this Idempotency-Key is still running."},
    "412": {"code": "precondition_failed", "title": "Precondition failed",
            "detail": "The record changed since you read it (ETag mismatch)."},
    "422": {"code": "idempotency_key_reused", "title": "Idempotency key reused",
            "detail": "This Idempotency-Key was used with a different request."},
    "428": {"code": "precondition_required", "title": "Precondition required",
            "detail": "Send If-Match with the ETag you read."},
    "429": {"code": "rate_limited", "title": "Too many requests",
            "detail": "Rate limit reached. Retry after 12 seconds.", "retry_after": 12},
}  # fmt: skip


def _problem_example(status_code: str) -> dict[str, Any]:
    body = PROBLEM_EXAMPLES[status_code]
    return {
        "type": f"https://numo9.ca/problems/{body['code']}",
        "status": int(status_code),
        "instance": "urn:numo9:request:5f0c2a9e1b",
        **body,
    }


def _problem_response(description: str, status_code: str = "") -> dict[str, Any]:
    media: dict[str, Any] = {"schema": {"$ref": "#/components/schemas/Problem"}}
    if status_code in PROBLEM_EXAMPLES:
        media["example"] = _problem_example(status_code)
    return {"description": description, "content": {"application/problem+json": media}}


#: Errors only some operations can return, keyed by operation id.
OPERATION_ERRORS: dict[str, dict[str, str]] = {
    "attachments_upload": {
        "413": "File larger than 25 MB (files.too_large)",
        "415": "File type not accepted or content doesn't match the extension "
        "(files.type_not_allowed / files.type_mismatch)",
        "503": "Object storage unavailable — retry later (files.storage_unavailable)",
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
            errors.update(OPERATION_ERRORS.get(operation.get("operationId", ""), {}))
            for status_code, description in errors.items():
                operation["responses"].setdefault(
                    status_code, _problem_response(description, status_code)
                )
    return result


# ---- webhooks (T30) ----------------------------------------------------------------------------

_SIGNATURE_HEADERS: list[dict[str, Any]] = [
    {
        "name": "Numo9-Signature",
        "in": "header",
        "required": True,
        "description": 't=<unix seconds>,v1=<hex HMAC-SHA256(secret, "<t>.<raw body>")> — two '
        "v1 values during a secret rotation. Reject timestamps more than 5 minutes away.",
        "schema": {"type": "string"},
        "example": "t=1793718000,v1=5d2c41f0e9…",
    },
    {
        "name": "Numo9-Event-Id",
        "in": "header",
        "required": True,
        "description": "The event id — the same on every retry and redelivery (deduplicate on it).",
        "schema": {"type": "string", "format": "uuid"},
    },
    {
        "name": "Numo9-Event-Type",
        "in": "header",
        "required": True,
        "schema": {"type": "string"},
    },
    {
        "name": "Numo9-Delivery-Attempt",
        "in": "header",
        "required": True,
        "schema": {"type": "integer", "minimum": 1},
    },
]


def field_schema(kind: str) -> dict[str, Any]:
    """JSON schema of a catalogue field description (``events.EventType.fields``)."""
    nullable = kind.endswith("| null")
    base = kind.replace("| null", "").strip()
    schema: dict[str, Any]
    if base.startswith("array of string"):
        schema = {"type": "array", "items": {"type": "string"}}
    elif base.startswith("array of"):
        schema = {"type": "array", "items": {"type": "object", "additionalProperties": True}}
    elif base == "integer":
        schema = {"type": "integer"}
    elif base == "object":
        schema = {"type": "object", "additionalProperties": True}
    elif base == "string (uuid)":
        schema = {"type": "string", "format": "uuid"}
    elif base == "string (date)":
        schema = {"type": "string", "format": "date"}
    elif base == "string (date-time)":
        schema = {"type": "string", "format": "date-time"}
    elif base == "string (decimal)":
        schema = {"type": "string", "pattern": r"^-?\d+\.\d{2}$", "examples": ["1017.00"]}
    else:
        schema = {"type": "string"}
    if nullable:
        schema["type"] = [schema["type"], "null"]
    return schema


def _example_value(name: str, schema: dict[str, Any]) -> Any:
    kind = schema["type"][0] if isinstance(schema["type"], list) else schema["type"]
    if kind == "array":
        return []
    if kind == "object":
        return {}
    if kind == "integer":
        return 1
    fmt = schema.get("format")
    if fmt == "uuid":
        return "3f1c9a52-7d0e-4c43-9b8e-2f6a1e0d5b71"
    if fmt == "date":
        return "2026-11-02"
    if fmt == "date-time":
        return "2026-11-02T15:00:00Z"
    if "pattern" in schema:
        return "1017.00"
    return {"number": "101", "currency": "CAD", "status": "approved"}.get(name, name)


def _component(name: str) -> str:
    return "WebhookData" + "".join(part.capitalize() for part in name.replace(".", "_").split("_"))


ENVELOPE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "description": "Every webhook body: the event envelope. `data` depends on `type`.",
    "properties": {
        "id": {"type": "string", "format": "uuid", "description": "Event id (deduplicate on it)"},
        "type": {"type": "string"},
        "created": {"type": "string", "format": "date-time"},
        "api_version": {"type": "string", "const": "1"},
        "organisation": {
            "type": "object",
            "properties": {"id": {"type": "string", "format": "uuid"}},
            "required": ["id"],
        },
        "data": {"type": "object"},
    },
    "required": ["id", "type", "created", "api_version", "organisation", "data"],
}


def add_webhooks(result: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    """Postprocessing hook: the OpenAPI 3.1 ``webhooks`` section from the event catalogue."""
    from .events import EVENT_TYPES

    schemas = result.setdefault("components", {}).setdefault("schemas", {})
    schemas["WebhookEnvelope"] = ENVELOPE_SCHEMA
    hooks: dict[str, Any] = {}
    for name, event in EVENT_TYPES.items():
        properties = {field: field_schema(kind) for field, kind in event.fields.items()}
        component = _component(name)
        schemas[component] = {
            "type": "object",
            "description": str(event.description),
            "properties": properties,
            "required": list(properties),
        }
        example = {
            "id": "3f1c9a52-7d0e-4c43-9b8e-2f6a1e0d5b71",
            "type": name,
            "created": "2026-11-02T15:00:00Z",
            "api_version": "1",
            "organisation": {"id": "7b0e8f5e-1c2d-4e3f-8a9b-0c1d2e3f4a5b"},
            "data": {f: _example_value(f, s) for f, s in properties.items()},
        }
        hooks[name] = {
            "post": {
                "operationId": f"webhook_{name.replace('.', '_')}",
                "summary": str(event.label),
                "description": f"{event.description} Answer any 2xx within 10 seconds; anything "
                "else is retried with exponential backoff for up to 72 hours.",
                "tags": ["Webhooks"],
                "parameters": _SIGNATURE_HEADERS,
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "allOf": [
                                    {"$ref": "#/components/schemas/WebhookEnvelope"},
                                    {
                                        "type": "object",
                                        "properties": {
                                            "type": {"const": name},
                                            "data": {"$ref": f"#/components/schemas/{component}"},
                                        },
                                    },
                                ]
                            },
                            "example": example,
                        }
                    },
                },
                "responses": {
                    "200": {"description": "Received (any 2xx acknowledges the delivery)"},
                    "default": {"description": "Not received: the delivery is retried"},
                },
            }
        }
    result["webhooks"] = hooks
    return result


def add_info(result: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    """Postprocessing hook: contact, licence and the operation tags' descriptions (lint)."""
    info = result.setdefault("info", {})
    info.setdefault(
        "contact", {"name": "Numo9 developer support", "url": "https://numo9.ca/developers"}
    )
    info.setdefault("license", {"name": "Proprietary", "identifier": "LicenseRef-Numo9-API-Terms"})
    known = {tag["name"] for tag in result.get("tags", [])}
    used: set[str] = set()
    for item in result.get("paths", {}).values():
        for operation in item.values():
            if isinstance(operation, dict):
                used.update(operation.get("tags", []))
    result.setdefault("tags", [])
    for tag in sorted(used - known):
        result["tags"].append({"name": tag})
    for tag in result["tags"]:
        tag.setdefault("description", f"{tag['name']} resources of the public API")
    for item in result.get("paths", {}).values():
        for method, operation in item.items():
            if isinstance(operation, dict) and not operation.get("description"):
                operation["description"] = _describe(method, operation)
    return result


def _describe(method: str, operation: dict[str, Any]) -> str:
    text = (operation.get("summary") or operation.get("operationId") or "").strip()
    parts = [text.rstrip(".") + "." if text else ""]
    if method == "get" and "list" in str(operation.get("operationId", "")):
        parts.append("Keyset-paginated: pass `next_cursor` back as `cursor`.")
    if method == "post":
        parts.append("Send an `Idempotency-Key` header to retry safely.")
    if method in ("patch", "put"):
        parts.append("Send `If-Match` with the ETag you read; a stale tag answers 412.")
    parts.append("Errors are RFC 9457 problem+json.")
    return " ".join(p for p in parts if p)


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
