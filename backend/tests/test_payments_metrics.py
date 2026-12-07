"""P-01-T18 — metrics ``payments_webhook_lag_seconds``, ``stripe_events_failed_total``; Sentry
tags. (Acceptance "visible in Grafana" needs the S-04 Prometheus / Grafana stack — not available
here; these tests prove the exposition Prometheus scrapes and the dashboard file.)

Covers: GET /metrics/payments is 404 without the token or with a wrong one, Prometheus text with
it; the lag summary by stage (delivery: Stripe created → received; processing: received →
processed) with quantiles, sum and count over the last hour; failed attempts counted per event
type (attempts of a still-failing event + retries of one that finally succeeded); the backlog and
gateway-state gauges; processing an event tags the Sentry scope (type, masked account, gateway);
the Grafana dashboard queries these metric names.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pytest
from django.test import Client, override_settings
from django.utils import timezone

from numo9.payments.metrics import render, sentry_tags
from numo9.payments.models import ConnectEvent, PaymentGatewayAccount
from numo9.payments.processing import process_event
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db
TOKEN = "scrape-" + "t" * 20  # a test placeholder


def event(
    n: int, *, created_ago: int, received_ago: int, processed_ago: int | None, **fields: object
) -> ConnectEvent:
    now = timezone.now()
    return ConnectEvent.objects.create(
        event_id=f"evt_metric_{n}",
        type=str(fields.pop("type", "account.updated")),
        account="acct_1QmapleTEST0001",
        payload={},
        stripe_created=now - dt.timedelta(seconds=created_ago),
        received_at=now - dt.timedelta(seconds=received_ago),
        processed_at=None if processed_ago is None else now - dt.timedelta(seconds=processed_ago),
        **fields,
    )


def test_the_endpoint_needs_the_token() -> None:
    client = Client()
    with override_settings(NUMO9_METRICS_TOKEN=""):
        assert client.get("/metrics/payments").status_code == 404
    with override_settings(NUMO9_METRICS_TOKEN=TOKEN):
        assert client.get("/metrics/payments").status_code == 404
        assert (
            client.get("/metrics/payments", headers={"Authorization": "Bearer nope"}).status_code
            == 404
        )
        ok = client.get("/metrics/payments", headers={"Authorization": f"Bearer {TOKEN}"})
    assert ok.status_code == 200 and ok["Content-Type"].startswith("text/plain; version=0.0.4")
    assert "# TYPE payments_webhook_lag_seconds summary" in ok.content.decode()


def test_lag_failures_backlog_and_states() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    PaymentGatewayAccount.objects.create(
        organisation=org, stripe_account_id="acct_1", status="active", charges_enabled=True
    )
    event(1, created_ago=100, received_ago=98, processed_ago=97, attempts=1)  # 2 s late, 1 s
    event(
        2, created_ago=100, received_ago=90, processed_ago=60, attempts=3, type="payout.paid"
    )  # 2 retries
    event(
        3,
        created_ago=50,
        received_ago=46,
        processed_ago=None,
        attempts=2,
        type="payout.paid",
        error="boom",
    )
    event(
        4, created_ago=7200, received_ago=7100, processed_ago=7000, attempts=1
    )  # older than an hour
    text = render()
    assert 'payments_webhook_lag_seconds{stage="delivery",quantile="1"} 10' in text
    assert 'payments_webhook_lag_seconds{stage="delivery",quantile="0.5"} 4' in text
    assert 'payments_webhook_lag_seconds_count{stage="delivery"} 3' in text
    assert 'payments_webhook_lag_seconds_sum{stage="delivery"} 16' in text
    assert 'payments_webhook_lag_seconds{stage="processing",quantile="1"} 30' in text
    assert 'payments_webhook_lag_seconds_count{stage="processing"} 2' in text
    assert 'stripe_events_failed_total{type="payout.paid"} 4' in text  # 2 retries + 2 failing
    assert 'stripe_events_failed_total{type="account.updated"}' not in text
    assert "stripe_events_unprocessed 1" in text
    assert 'payments_gateways{state="active"} 1' in text


def test_processing_tags_the_sentry_scope(monkeypatch: pytest.MonkeyPatch) -> None:
    import sentry_sdk

    seen: dict[str, str] = {}

    class Scope:
        def set_tag(self, key: str, value: str) -> None:
            seen[key] = value

    monkeypatch.setattr(sentry_sdk, "get_isolation_scope", lambda: Scope())
    row = event(5, created_ago=5, received_ago=4, processed_ago=None)
    assert process_event(row.pk) == "unknown"
    assert seen == {
        "payments.event_type": "account.updated",
        "payments.account": "acct_…0001",
        "payments.gateway": "-",
    }
    assert sentry_tags(row)["payments.event_type"] == "account.updated"


def test_the_grafana_dashboard_charts_these_metrics() -> None:
    path = Path(__file__).resolve().parents[2] / "infra/monitoring/grafana/dashboards/payments.json"
    dashboard = json.loads(path.read_text())
    queries = " ".join(t["expr"] for panel in dashboard["panels"] for t in panel["targets"])
    for name in (
        "payments_webhook_lag_seconds",
        "stripe_events_failed_total",
        "stripe_events_unprocessed",
    ):
        assert name in queries
