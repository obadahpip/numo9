"""Q-04-T09 — analytics goals: trial started, accountant sign-up, demo created (browser, see the
website's funnel events) and subscription started (server, from the billing webhook).

Acceptance "goals recorded on staging" is manual (Plausible on staging); here: the server goal is
sent once, after commit, without personal data, for a subscription that starts — not for a
payment recovery — and never breaks billing.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from typing import Any
from unittest import mock

import pytest
import requests
from django.test import override_settings

from numo9.platform import analytics
from tests.billing_helpers import (
    FakeGateway,
    deliver,
    owned_org,
    sold_package,
    stripe_event,
    stripe_subscription,
)

pytestmark = pytest.mark.django_db
POST = "numo9.platform.analytics.requests.post"
URL = "https://stats.numo9.example/api/event"
T = int(dt.datetime.now(dt.UTC).timestamp()) - 600


@pytest.fixture(autouse=True)
def packages() -> Iterator[None]:
    FakeGateway.reset()
    sold_package("growth", 4900, 49000)
    yield


def test_off_without_an_endpoint() -> None:
    with mock.patch(POST) as post:
        assert analytics.send_goal("subscription_started") is False
    post.assert_not_called()


@override_settings(
    NUMO9_ANALYTICS_EVENTS_URL=URL,
    NUMO9_ANALYTICS_DOMAIN="www.numo9.example",
    NUMO9_WEBSITE_URL="https://www.numo9.example",
)
def test_goal_sent_after_commit_without_personal_data(
    django_capture_on_commit_callbacks: Any,
) -> None:
    answer = mock.Mock(status_code=202)
    with mock.patch(POST, return_value=answer) as post:
        with django_capture_on_commit_callbacks(execute=False) as callbacks:
            assert analytics.send_goal(
                "subscription_started", path="/subscribe", props={"package": "growth"}
            )
            assert analytics.send_goal("unknown_goal") is False
        post.assert_not_called()  # not before the commit
        for callback in callbacks:
            callback()
    post.assert_called_once()
    assert post.call_args.args == (URL,)
    assert post.call_args.kwargs["json"] == {
        "name": "subscription_started",
        "url": "https://www.numo9.example/subscribe",
        "domain": "www.numo9.example",
        "props": {"package": "growth", "locale": "en-CA"},
    }
    assert post.call_args.kwargs["headers"]["User-Agent"] == analytics.USER_AGENT
    assert "X-Forwarded-For" not in post.call_args.kwargs["headers"]


@override_settings(NUMO9_ANALYTICS_EVENTS_URL=URL)
def test_failures_are_logged_never_raised() -> None:
    with mock.patch(POST, side_effect=requests.Timeout):
        assert analytics._post({"name": "subscription_started"}) is False
    with mock.patch(POST, return_value=mock.Mock(status_code=400)):
        assert analytics._post({"name": "subscription_started"}) is False


def _events(org: Any, cus: str, sub: str, statuses: list[str]) -> list[dict[str, Any]]:
    meta = {"numo9_org": str(org.public_id), "numo9_package": "growth", "numo9_interval": "month"}
    events = [
        stripe_event(
            "checkout.session.completed",
            {
                "mode": "subscription",
                "customer": cus,
                "subscription": sub,
                "payment_status": "paid",
                "metadata": meta,
            },
            created=T,
            event_id=f"evt_{sub}_0",
        )
    ]
    for k, status in enumerate(statuses, start=1):
        events.append(
            stripe_event(
                "customer.subscription.updated" if k > 1 else "customer.subscription.created",
                stripe_subscription(sub_id=sub, customer=cus, status=status),
                created=T + k,
                event_id=f"evt_{sub}_{k}",
            )
        )
    return events


def _record(sent: list[dict[str, Any]], body: dict[str, Any]) -> bool:
    sent.append(body)
    return True


@override_settings(NUMO9_ANALYTICS_EVENTS_URL=URL, NUMO9_WEBSITE_URL="https://www.numo9.example")
def test_billing_sends_subscription_started_once_not_on_recovery(
    django_capture_on_commit_callbacks: Any,
) -> None:
    org, _ = owned_org("Goal Bakery Inc.", "goal@maple.ca")
    sent: list[dict[str, Any]] = []
    with (
        mock.patch.object(analytics, "_post", side_effect=lambda body: _record(sent, body)),
        django_capture_on_commit_callbacks(execute=True),
    ):
        for event in _events(org, "cus_goal", "sub_goal", ["active", "past_due", "active"]):
            deliver(event)
    started = [b for b in sent if b["name"] == "subscription_started"]
    assert len(started) == 1, sent  # past_due → active is a recovery, not a start
    assert started[0]["props"]["package"] == "growth"
    assert started[0]["props"]["locale"] == "en-CA"
    assert "Goal" not in str(started[0]) and "goal@maple.ca" not in str(started[0])


def test_language_dimension_on_server_goals() -> None:
    """X-03-T15 — the server's goal carries the same ``locale`` property as browser events."""
    assert analytics.analytics_locale("fr-ca") == "fr-CA"
    assert analytics.analytics_locale("fr") == "fr-CA"
    assert analytics.analytics_locale("en-ca") == "en-CA"
    assert analytics.analytics_locale(None) == "en-CA"


@override_settings(NUMO9_ANALYTICS_EVENTS_URL=URL, NUMO9_WEBSITE_URL="https://www.numo9.example")
def test_french_organisation_subscription_is_counted_as_french(
    django_capture_on_commit_callbacks: Any,
) -> None:
    org, _ = owned_org("Boulangerie Érable inc.", "erable@maple.ca")
    org.default_ui_locale = "fr-ca"
    org.save(update_fields=["default_ui_locale"])
    sent: list[dict[str, Any]] = []
    with (
        mock.patch.object(analytics, "_post", side_effect=lambda body: _record(sent, body)),
        django_capture_on_commit_callbacks(execute=True),
    ):
        for event in _events(org, "cus_fr", "sub_fr", ["active"]):
            deliver(event)
    started = [b for b in sent if b["name"] == "subscription_started"]
    assert [b["props"]["locale"] for b in started] == ["fr-CA"]
