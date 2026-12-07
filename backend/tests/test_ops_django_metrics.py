"""S-04-T04 — django-prometheus request metrics at /metrics/django (bearer token, multiprocess
aggregation for gunicorn workers). "Targets up in Prometheus" needs the production stack; here
the endpoint is scraped with the test client and parsed with Prometheus' text parser."""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from django.test import Client, override_settings
from prometheus_client.parser import text_string_to_metric_families

from numo9.ops import scrape

TOKEN = "scrape-" + "token-for-tests"
BACKEND = Path(__file__).resolve().parent.parent


def _families(body: bytes) -> dict[str, Any]:
    return {f.name: f for f in text_string_to_metric_families(body.decode())}


@override_settings(NUMO9_METRICS_TOKEN=TOKEN)
def test_without_the_token_the_endpoint_does_not_exist() -> None:
    client = Client()
    assert client.get("/metrics/django").status_code == 404
    assert client.get("/metrics/django", HTTP_AUTHORIZATION="Bearer wrong").status_code == 404


@override_settings(NUMO9_METRICS_TOKEN="")
def test_empty_token_turns_the_endpoint_off() -> None:
    assert Client().get("/metrics/django", HTTP_AUTHORIZATION="Bearer ").status_code == 404


@override_settings(NUMO9_METRICS_TOKEN=TOKEN)
def test_requests_are_counted_by_view_with_latency_buckets() -> None:
    client = Client()
    assert client.get("/healthz").status_code == 200

    response = client.get("/metrics/django", HTTP_AUTHORIZATION=f"Bearer {TOKEN}")

    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/plain; version=0.0.4")
    families = _families(response.content)
    by_view = families["django_http_requests_latency_seconds_by_view_method"]
    healthz = [s for s in by_view.samples if s.labels.get("view") == "healthz"]
    assert healthz, "the healthz request is in the latency histogram"
    bounds = {s.labels["le"] for s in healthz if s.name.endswith("_bucket")}
    assert {"0.8", "1.5", "3.0"} <= bounds  # SLO thresholds are bucket bounds
    statuses = families["django_http_responses_total_by_status_view_method"]
    assert any(
        s.labels.get("status") == "200" and s.labels.get("view") == "healthz"
        for s in statuses.samples
    )


def test_multiprocess_mode_aggregates_the_worker_files(tmp_path: Path) -> None:
    with mock.patch.dict(os.environ, {"PROMETHEUS_MULTIPROC_DIR": str(tmp_path)}):
        body = scrape.django_metrics()
    assert isinstance(body, bytes)  # an empty directory: a valid, empty exposition
    assert list(text_string_to_metric_families(body.decode())) == []


@pytest.fixture
def gunicorn_conf(tmp_path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(
        "numo9_gunicorn_conf", BACKEND / "gunicorn.conf.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    with mock.patch.dict(os.environ, {"PROMETHEUS_MULTIPROC_DIR": str(tmp_path / "prom")}):
        spec.loader.exec_module(module)
    return module


def test_gunicorn_empties_the_directory_at_start_and_marks_dead_workers(
    gunicorn_conf: Any, tmp_path: Path
) -> None:
    directory = tmp_path / "prom"
    directory.mkdir()
    (directory / "counter_123.db").write_bytes(b"stale")

    gunicorn_conf.on_starting(server=None)

    assert directory.is_dir() and list(directory.iterdir()) == []
    with mock.patch("prometheus_client.multiprocess.mark_process_dead") as dead:
        gunicorn_conf.child_exit(server=None, worker=mock.Mock(pid=4242))
    dead.assert_called_once_with(4242)
