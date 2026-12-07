"""Runtime fallback report (X-01-T19): a message missing in French is shown in English by the web
app and reported once — Sentry event ``missing_i18n_key`` with key and route, rate-limited."""

from __future__ import annotations

from collections.abc import Iterator
from unittest import mock

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from numo9.i18n import api

URL = "/api/v1/i18n/missing-key"
BODY = {
    "key": "sales.invoice.title",
    "route": "/o/3f2a9c1e-77aa/sales/invoices/42",
    "locale": "fr-CA",
}


@pytest.fixture(autouse=True)
def clean_cache() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def sentry() -> Iterator[mock.MagicMock]:
    with mock.patch("sentry_sdk.capture_message") as capture:
        yield capture


def test_one_event_with_key_and_route_then_rate_limited(sentry: mock.MagicMock) -> None:
    client = APIClient(enforce_csrf_checks=True)  # a beacon: no session, no CSRF token
    tags: list[dict[str, str]] = []
    with mock.patch("sentry_sdk.Scope.set_tag", autospec=True) as set_tag:
        assert client.post(URL, BODY, format="json").status_code == 204
        tags = [{call.args[1]: call.args[2]} for call in set_tag.call_args_list]
    sentry.assert_called_once_with("missing_i18n_key", level="warning")
    assert {"i18n.key": "sales.invoice.title"} in tags
    assert {"i18n.route": "/o/:id/sales/invoices/:id"} in tags  # one event per screen
    # The same key on the same screen (another invoice) within the hour: no new event.
    again = {**BODY, "route": "/o/3f2a9c1e-77aa/sales/invoices/43"}
    assert client.post(URL, again, format="json").status_code == 204
    assert sentry.call_count == 1
    # Another key: its own event.
    client.post(URL, {**BODY, "key": "sales.invoice.due"}, format="json")
    assert sentry.call_count == 2


def test_hourly_budget_caps_a_flood(sentry: mock.MagicMock) -> None:
    with mock.patch.object(api, "REPORT_BUDGET", 3):
        for n in range(10):
            api.report_missing_key(f"area.key{n}", "/o/x/home", "fr-CA")
    assert sentry.call_count == 3


@pytest.mark.parametrize(
    "body",
    [
        {**BODY, "key": "<script>alert(1)</script>"},
        {**BODY, "key": "nodot"},
        {**BODY, "route": "https://evil.example/x"},
        {**BODY, "route": "/" + "a" * 300},
        {**BODY, "locale": "de-DE"},
        {"key": "sales.invoice.title"},
    ],
)
def test_malformed_reports_are_refused(body: dict[str, str], sentry: mock.MagicMock) -> None:
    assert APIClient().post(URL, body, format="json").status_code == 400
    sentry.assert_not_called()
