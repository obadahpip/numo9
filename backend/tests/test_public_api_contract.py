"""Contract tests of the public API from its own OpenAPI 3.1 document (W-01-T12 … T17, T31):
Schemathesis generates requests for every documented read operation and checks each response
against the document — no server error, a documented status code, the documented content type
(problem+json for errors) and a body matching the schema. Runs against a seeded organisation
(chart of accounts, tax table, a posted invoice) with an API key holding every scope."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
import schemathesis
from django.core.handlers.wsgi import WSGIHandler
from django.core.signals import request_finished, request_started
from django.db import close_old_connections
from hypothesis import HealthCheck, settings
from schemathesis import checks as st_checks
from schemathesis.specs.openapi import checks as oa_checks

from tests.public_api_helpers import ALL_SCOPES, issue_key
from tests.sales_helpers import sales_books

pytestmark = [pytest.mark.django_db]

CHECKS = [
    st_checks.not_a_server_error,
    oa_checks.status_code_conformance,
    oa_checks.content_type_conformance,
    oa_checks.response_schema_conformance,
]


@pytest.fixture
def seeded(settings: Any) -> dict[str, Any]:
    settings.ALLOWED_HOSTS = ["*"]
    settings.NUMO9_PUBLIC_API_RATE_LIMIT_ENABLED = False
    books = sales_books("Contract Test Co.")
    _key, plain = issue_key(books["org"], ALL_SCOPES)
    return {**books, "plain": plain}


@pytest.fixture
def wsgi_app() -> Iterator[WSGIHandler]:
    """Django's WSGI app, in the test's transaction: like the test client, the per-request
    connection closing is switched off (it would close the test's connection)."""
    request_started.disconnect(close_old_connections)
    request_finished.disconnect(close_old_connections)
    try:
        yield WSGIHandler()
    finally:
        request_started.connect(close_old_connections)
        request_finished.connect(close_old_connections)


@pytest.fixture
def public_schema(seeded: dict[str, Any], wsgi_app: WSGIHandler) -> Any:
    return schemathesis.openapi.from_wsgi("/api/public/v1/openapi.json", wsgi_app)


schema = schemathesis.pytest.from_fixture("public_schema")


@schema.include(method="GET").parametrize()
@settings(
    max_examples=8,
    deadline=None,
    suppress_health_check=list(HealthCheck),
    database=None,
)
def test_read_operations_conform(case: Any, seeded: dict[str, Any]) -> None:
    case.call_and_validate(headers={"Authorization": f"Bearer {seeded['plain']}"}, checks=CHECKS)


def _first_id(schema_: Any, path: str, auth: dict[str, str]) -> str:
    case = schema_[path]["GET"].Case(query={"limit": 1})
    response = case.call(headers=auth)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data, path
    return str(data[0]["id"])


def test_real_records_conform(public_schema: Any, seeded: dict[str, Any]) -> None:
    """The success bodies (200 with real ids) match the document, not only the error bodies."""
    auth = {"Authorization": f"Bearer {seeded['plain']}"}
    for path in (
        "/api/public/v1/organisation",
        "/api/public/v1/credential",
        "/api/public/v1/tracking",
        "/api/public/v1/accounts",
        "/api/public/v1/tax-codes",
    ):
        case = public_schema[path]["GET"].Case()
        response = case.call_and_validate(headers=auth, checks=CHECKS)
        assert response.status_code == 200, path
    for collection in ("/api/public/v1/accounts", "/api/public/v1/tax-codes"):
        record = _first_id(public_schema, collection, auth)
        case = public_schema[f"{collection}/{{public_id}}"]["GET"].Case(
            path_parameters={"public_id": record}
        )
        response = case.call_and_validate(headers=auth, checks=CHECKS)
        assert response.status_code == 200, collection
