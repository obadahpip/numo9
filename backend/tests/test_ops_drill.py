"""S-04-T13 — the alert drill switch /ops/test-alert: raising it exposes numo9_test_alert_active
(the NUMO9TestAlert rule's metric) with who raised it, it clears on DELETE or by itself, and both
are audited. The drill itself (every alert class fired on the production stack and received)
needs the server."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.core.cache import cache
from django.test import Client, override_settings
from prometheus_client.parser import text_string_to_metric_families

from numo9.audit.models import AuditEvent
from numo9.ops import drill
from tests.test_platform_lists import staff

pytestmark = pytest.mark.django_db
URL = "/api/v1/platform/ops/test-alert"
TOKEN = "scrape-" + "d" * 20  # a test placeholder


@pytest.fixture(autouse=True)
def _clear() -> Any:
    cache.delete(drill.CACHE_KEY)
    yield
    cache.delete(drill.CACHE_KEY)


def _metric() -> dict[str, Any]:
    with override_settings(NUMO9_METRICS_TOKEN=TOKEN):
        body = Client().get("/metrics/business", HTTP_AUTHORIZATION=f"Bearer {TOKEN}").content
    family = next(
        f
        for f in text_string_to_metric_families(body.decode())
        if f.name == "numo9_test_alert_active"
    )
    [sample] = family.samples
    return {"value": sample.value, **sample.labels}


def test_raise_exposes_the_metric_and_clear_removes_it() -> None:
    owner = staff("platform_owner")
    assert _metric() == {"value": 0, "raised_by": ""}

    raised = owner.post(URL, {"minutes": 5}, content_type="application/json")

    assert raised.status_code == 201, raised.content
    body = raised.json()
    assert body["active"] is True and body["raised_by"]
    expires = dt.datetime.fromisoformat(body["expires_at"].replace("Z", "+00:00"))
    raised_at = dt.datetime.fromisoformat(body["raised_at"].replace("Z", "+00:00"))
    assert dt.timedelta(minutes=4, seconds=59) < expires - raised_at <= dt.timedelta(minutes=5)
    assert _metric() == {"value": 1, "raised_by": body["raised_by"]}
    assert owner.get(URL).json()["active"] is True

    assert owner.delete(URL).status_code == 204
    assert _metric() == {"value": 0, "raised_by": ""}
    assert owner.get(URL).json() == {
        "active": False,
        "raised_by": "",
        "raised_at": None,
        "expires_at": None,
    }
    actions = list(
        AuditEvent.platform_events.filter(action__startswith="platform.ops.test_alert")
        .order_by("id")
        .values_list("action", flat=True)
    )
    assert actions == ["platform.ops.test_alert.raised", "platform.ops.test_alert.cleared"]


def test_the_switch_expires_by_itself() -> None:
    staff("platform_owner").post(URL, {"minutes": 1}, content_type="application/json")
    state = cache.get(drill.CACHE_KEY)
    state["expires_at"] = (dt.datetime.now(dt.UTC) - dt.timedelta(seconds=1)).isoformat()
    cache.set(drill.CACHE_KEY, state, 60)
    assert drill.current() is None
    assert _metric()["value"] == 0


@pytest.mark.parametrize("minutes", [0, 61])
def test_minutes_are_bounded(minutes: int) -> None:
    response = staff("platform_owner").post(
        URL, {"minutes": minutes}, content_type="application/json"
    )
    assert response.status_code == 400
    assert drill.current() is None


def test_only_the_platform_owner_can_raise_it() -> None:
    support = staff("platform_support")  # sees monitoring, can't run drills
    assert support.post(URL, {}, content_type="application/json").status_code in (403, 404)
    assert drill.current() is None
