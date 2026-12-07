"""W-01-T08 — tenant sweep of every ``/api/public/v1`` route with Org 2's API key **and** OAuth
token: Org 1's object ids answer 404, lists never contain Org 1's rows; the sweep catches a
leaky list and a leaky detail view, and the project's public routes pass it."""

from __future__ import annotations

from io import StringIO

import pytest
from django.core.management import CommandError, call_command

pytestmark = [pytest.mark.django_db, pytest.mark.tenant_isolation]


def sweep(urlconf: str) -> tuple[str, CommandError | None]:
    out = StringIO()
    try:
        call_command("public_api_sweep", urlconf=urlconf, stdout=out)
    except CommandError as exc:
        return out.getvalue(), exc
    return out.getvalue(), None


def test_project_public_routes_have_no_leaks() -> None:
    report, error = sweep("numo9.urls")
    assert error is None, report
    assert "0 failing" in report


def test_clean_views_pass_with_both_credentials() -> None:
    report, error = sweep("tests.public_api_sweep_urls")
    assert error is None, report
    assert "public_api_sweep: 2 routes × 2 credentials — 0 failing" in report
    assert "own:GET=200" in report and "org1:GET=404" in report
    assert report.count("OK   api_key") == 2 and report.count("OK   oauth") == 2


def test_leaky_list_is_caught() -> None:
    report, error = sweep("tests.public_api_sweep_leaky_list_urls")
    assert error is not None
    assert "returned Org 1's row" in report and "api_key" in report and "oauth" in report


def test_leaky_detail_is_caught() -> None:
    report, error = sweep("tests.public_api_sweep_leaky_detail_urls")
    assert error is not None
    assert "GET /api/public/v1/widgets/" in report and "→ 200, expected 404" in report
