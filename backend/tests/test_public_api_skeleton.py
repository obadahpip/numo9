"""W-01-T03 — the public API skeleton: ``/api/public/v1/`` answers JSON, and every error —
unknown route 404, validation 400, malformed JSON 400, 402, 429, unexpected 500 — is an RFC 9457
``application/problem+json`` body with ``type``, ``title``, ``status``, ``detail``, ``instance``
(the request id) and a stable ``code``."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client, override_settings

pytestmark = [pytest.mark.django_db, pytest.mark.urls("tests.public_api_skeleton_urls")]

PROBLEM = "application/problem+json"


def _problem(response: Any, status: int, code: str) -> dict[str, Any]:
    assert response.status_code == status, response.content
    assert response["Content-Type"] == PROBLEM
    body: dict[str, Any] = response.json()
    assert body["status"] == status and body["code"] == code
    assert body["type"] == f"https://numo9.ca/problems/{code}"
    assert body["title"] and body["detail"]
    assert body["instance"] == f"urn:numo9:request:{response['X-Request-ID']}"
    return body


def test_root_is_json_without_credential() -> None:
    response = Client().get("/api/public/v1/")
    assert response.status_code == 200 and response["Content-Type"] == "application/json"
    assert response.json()["api_version"] == "1"


def test_unknown_route_is_problem_404_for_every_method() -> None:
    client = Client()
    for verb in ("get", "post", "patch", "delete"):
        body = _problem(getattr(client, verb)("/api/public/v1/nope/123"), 404, "not_found")
        assert body["title"] == "Not Found"


def test_validation_error_is_problem_400_with_field_errors() -> None:
    response = Client().post(
        "/api/public/v1/_test/x",
        {"name": "far too long", "lines": ["1.00", "abc"]},
        content_type="application/json",
    )
    body = _problem(response, 400, "validation_failed")
    assert set(body["errors"]) == {"name", "lines[1]"}
    assert body["errors"]["name"][0]["code"] == "max_length"
    assert body["errors"]["name"][0]["message"]


def test_malformed_json_is_problem_400() -> None:
    response = Client().post("/api/public/v1/_test/x", "{not json", content_type="application/json")
    _problem(response, 400, "malformed_request")


def test_402_and_429_are_problems() -> None:
    body = _problem(Client().get("/api/public/v1/_test/402"), 402, "product_not_in_package")
    assert "Payroll" in body["detail"]
    body = _problem(Client().get("/api/public/v1/_test/429"), 429, "rate_limited")
    assert body["retry_after"] == 7


def test_unexpected_error_is_problem_500_and_logged(caplog: pytest.LogCaptureFixture) -> None:
    with override_settings(DEBUG=False):
        response = Client(raise_request_exception=False).get("/api/public/v1/_test/500")
    _problem(response, 500, "server_error")
    assert "public_api.unhandled" in caplog.text


def test_french_detail() -> None:
    response = Client().get("/api/public/v1/nope", headers={"Accept-Language": "fr-CA"})
    body = _problem(response, 404, "not_found")
    assert body["detail"].startswith("Cette ressource n'existe pas")


@pytest.mark.urls("numo9.urls")
def test_paths_with_control_characters_are_problem_json_404() -> None:
    """Found by the seeded contract fuzzing (W-01-T31): a newline in a path segment escaped the
    catch-all route and Django answered its HTML 404."""
    for path in (
        "/api/public/v1/payments/%0A/unallocate",
        "/api/public/v1/x%0Ay",
        "/api/public/v1/%0D",
    ):
        response = Client().post(path)
        assert response.status_code == 404, path
        assert response["Content-Type"].startswith("application/problem+json"), path
