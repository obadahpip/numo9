"""W-01-T30 — the generated OpenAPI 3.1 document: problem+json error schemas with an example per
status on every operation, an OpenAPI ``webhooks`` entry per catalogue event with the signature
headers, the envelope and a typed ``data`` schema, and examples that validate against their own
schemas; every operation described (the Spectral ``spectral:oas`` lint runs on the same
document, see the commit)."""

from __future__ import annotations

import json
from typing import Any

import pytest
from django.core.management import call_command
from django.test import Client
from jsonschema import Draft202012Validator

from numo9.public_api.events import EVENT_TYPES
from numo9.public_api.openapi import public_schema

pytestmark = pytest.mark.django_db


@pytest.fixture(scope="module")
def schema() -> dict[str, Any]:
    return public_schema()


def resolve(schema: dict[str, Any], node: dict[str, Any]) -> dict[str, Any]:
    """Inline the document's components so jsonschema can validate an example."""
    return {**node, "$defs": schema["components"]["schemas"]}


def rewrite_refs(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: (v.replace("#/components/schemas/", "#/$defs/") if k == "$ref" else rewrite_refs(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [rewrite_refs(v) for v in value]
    return value


def test_webhooks_section_covers_the_catalogue(schema: dict[str, Any]) -> None:
    assert schema["openapi"] == "3.1.0"
    assert set(schema["webhooks"]) == set(EVENT_TYPES)
    revised = schema["webhooks"]["invoice.revised"]["post"]
    headers = {p["name"] for p in revised["parameters"]}
    assert headers == {
        "Numo9-Signature",
        "Numo9-Event-Id",
        "Numo9-Event-Type",
        "Numo9-Delivery-Attempt",
    }
    data = schema["components"]["schemas"]["WebhookDataInvoiceRevised"]
    assert data["properties"]["number_display"] == {"type": "string"}
    assert data["properties"]["total"]["pattern"]
    assert data["properties"]["due_date"]["type"] == ["string", "null"]
    assert "WebhookEnvelope" in schema["components"]["schemas"]


def test_every_webhook_example_validates_against_its_schema(schema: dict[str, Any]) -> None:
    defs = rewrite_refs(schema["components"]["schemas"])
    for name, item in schema["webhooks"].items():
        media = item["post"]["requestBody"]["content"]["application/json"]
        validator = Draft202012Validator({**rewrite_refs(media["schema"]), "$defs": defs})
        errors = [e.message for e in validator.iter_errors(media["example"])]
        assert errors == [], (name, errors)
        assert media["example"]["type"] == name


def test_problem_responses_with_examples_on_every_operation(schema: dict[str, Any]) -> None:
    problem = rewrite_refs(schema["components"]["schemas"]["Problem"])
    validator = Draft202012Validator(problem)
    operations = 0
    for path, item in schema["paths"].items():
        for method, operation in item.items():
            if not isinstance(operation, dict) or "responses" not in operation:
                continue
            operations += 1
            assert operation.get("description"), (method, path)
            for code in ("401", "402", "403", "404", "429"):
                media = operation["responses"][code]["content"]["application/problem+json"]
                assert media["schema"] == {"$ref": "#/components/schemas/Problem"}
                assert not list(validator.iter_errors(media["example"]))
                assert media["example"]["status"] == int(code)
            if method == "post":
                assert "422" in operation["responses"]
    assert operations >= 30


def test_served_document_and_command_match(tmp_path: Any) -> None:
    served = Client().get("/api/public/v1/openapi.json")
    assert served.status_code == 200
    out = tmp_path / "openapi.json"
    call_command("public_api_schema", out=str(out))
    written = json.loads(out.read_text())
    assert set(written["webhooks"]) == set(served.json()["webhooks"])
    assert written["paths"].keys() == served.json()["paths"].keys()


def test_committed_document_is_up_to_date(schema: dict[str, Any]) -> None:
    """T33: docs/api/openapi-public-v1.json feeds the typed client (openapi-typescript) and the
    collection; regenerate both when the API changes:
    ``python manage.py public_api_schema --out ../docs/api/openapi-public-v1.json`` then
    ``pnpm --filter @numo9/frontend run api:types``."""
    from pathlib import Path

    from django.conf import settings

    committed = Path(settings.BASE_DIR).parent / "docs" / "api" / "openapi-public-v1.json"
    assert json.loads(committed.read_text()) == json.loads(json.dumps(schema, default=str))
