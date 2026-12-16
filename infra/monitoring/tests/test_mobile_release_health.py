"""Y-04-T24: mobile release health as code — the Sentry exporter writes the metrics the alert and
the dashboard read; the crash-spike fixture crosses the alert threshold, the healthy one doesn't."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
MON = ROOT / "infra" / "monitoring"
MOBILE = MON / "mobile"
EXPORTER = MOBILE / "sentry_release_health.py"
FIXTURES = MOBILE / "fixtures"


def _exporter() -> Any:
    spec = importlib.util.spec_from_file_location("sentry_release_health", EXPORTER)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


rh = _exporter()


def _samples(text: str) -> list[Any]:
    parser = pytest.importorskip("prometheus_client.parser")
    return [s for family in parser.text_string_to_metric_families(text) for s in family.samples]


def _run(tmp_path: Path, *args: str, env: dict[str, str] | None = None) -> tuple[int, str]:
    result = subprocess.run(
        [sys.executable, str(EXPORTER), "--textfile-dir", str(tmp_path), *args],
        env={"PATH": "/usr/bin:/bin", **(env or {})},
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode, (tmp_path / "numo9_mobile.prom").read_text(encoding="utf-8")


def _value(samples: list[Any], name: str, **labels: str) -> float:
    for sample in samples:
        if sample.name == name and all(sample.labels.get(k) == v for k, v in labels.items()):
            return float(sample.value)
    raise KeyError(f"{name} {labels}")


def _alert() -> dict[str, Any]:
    rules = yaml.safe_load((MON / "prometheus" / "rules" / "numo9.yml").read_text("utf-8"))
    return next(
        r for g in rules["groups"] for r in g["rules"] if r["alert"] == "NUMO9MobileCrashFreeLow"
    )


def _fires(samples: list[Any]) -> bool:
    """The alert's crash-free branch, evaluated on one scrape (mirrors the rule's expr)."""
    sessions = {
        (s.labels["release"], s.labels["window"]): s.value
        for s in samples
        if s.name == "numo9_mobile_sessions"
    }
    return any(
        s.value < 0.99 and sessions.get((s.labels["release"], s.labels["window"]), 0) >= 50
        for s in samples
        if s.name == "numo9_mobile_crash_free_sessions_ratio"
    )


def test_fixture_run_writes_every_metric_with_release_labels(tmp_path: Path) -> None:
    code, text = _run(tmp_path, "--fixture", str(FIXTURES / "healthy"))
    assert code == 0
    samples = _samples(text)
    names = {s.name for s in samples}
    for metric in (
        "numo9_mobile_crash_free_sessions_ratio",
        "numo9_mobile_crash_free_users_ratio",
        "numo9_mobile_sessions",
        "numo9_mobile_users",
        "numo9_mobile_adoption_ratio",
        "numo9_mobile_anr_rate_ratio",
        "numo9_mobile_app_start_seconds",
        "numo9_mobile_release_health_up",
        "numo9_mobile_release_health_last_run_timestamp_seconds",
    ):
        assert metric in names, metric
    assert _value(samples, "numo9_mobile_release_health_up") == 1
    release = {"release": "ca.numo9.app@1.2.0+42", "window": "24h"}
    assert _value(samples, "numo9_mobile_sessions", **release) == 6000
    assert _value(samples, "numo9_mobile_crash_free_sessions_ratio", **release) == 0.997
    assert _value(samples, "numo9_mobile_adoption_ratio", **release) == pytest.approx(6000 / 8200)
    assert _value(samples, "numo9_mobile_app_start_seconds", kind="cold", **release) == 1.83
    every = [s for s in samples if s.labels.get("release") == "all"]
    assert {s.labels["version"] for s in every} == {"all"}
    tagged = [s for s in samples if s.labels.get("release", "").startswith("ca.numo9.app@")]
    assert {s.labels["version"] for s in tagged} == {"1.2.0", "1.1.0"}
    assert {s.labels["window"] for s in tagged} == {"1h", "24h"}


def test_crash_spike_crosses_the_alert_threshold_and_healthy_does_not(tmp_path: Path) -> None:
    _, healthy = _run(tmp_path / "healthy", "--fixture", str(FIXTURES / "healthy"))
    _, spike = _run(tmp_path / "spike", "--fixture", str(FIXTURES / "crash-spike"))
    assert not _fires(_samples(healthy))
    assert _fires(_samples(spike))
    expr = _alert()["expr"]
    for metric in (
        "numo9_mobile_crash_free_sessions_ratio",
        "numo9_mobile_sessions",
        "numo9_mobile_release_health_up",
        "numo9_mobile_release_health_last_run_timestamp_seconds",
    ):
        assert metric in expr
    assert "< 0.99" in expr and ">= 50" in expr


def test_a_small_release_alone_does_not_page(tmp_path: Path) -> None:
    fixture = tmp_path / "fixture"
    fixture.mkdir()
    for path in (FIXTURES / "healthy").glob("*.json"):
        (fixture / path.name).write_text(path.read_text("utf-8"), "utf-8")
    grouped = json.loads((fixture / "sessions-1h-grouped.json").read_text("utf-8"))
    grouped["groups"][-1]["totals"]["crash_free_rate(session)"] = 0.5  # 10 sessions only
    (fixture / "sessions-1h-grouped.json").write_text(json.dumps(grouped), "utf-8")
    _, text = _run(tmp_path / "out", "--fixture", str(fixture))
    assert not _fires(_samples(text))


def test_sentry_failure_is_a_metric_not_silence(tmp_path: Path) -> None:
    code, text = _run(tmp_path, "--fixture", str(tmp_path / "missing"))
    assert code == 1
    samples = _samples(text)
    assert _value(samples, "numo9_mobile_release_health_up") == 0
    assert "numo9_mobile_crash_free_sessions_ratio" not in {s.name for s in samples}
    code, text = _run(tmp_path, env={})  # no credentials
    assert code == 2
    assert _value(_samples(text), "numo9_mobile_release_health_up") == 0


def test_optional_queries_fail_soft(tmp_path: Path) -> None:
    fixture = tmp_path / "fixture"
    fixture.mkdir()
    for path in (FIXTURES / "healthy").glob("sessions-*.json"):
        (fixture / path.name).write_text(path.read_text("utf-8"), "utf-8")
    code, text = _run(tmp_path / "out", "--fixture", str(fixture))
    assert code == 0
    names = {s.name for s in _samples(text)}
    assert "numo9_mobile_crash_free_sessions_ratio" in names
    assert "numo9_mobile_anr_rate_ratio" not in names
    assert "numo9_mobile_app_start_seconds" not in names


def test_queries_sent_to_sentry() -> None:
    calls: list[tuple[str, list[tuple[str, str]]]] = []

    def fetch(endpoint: str, params: list[tuple[str, str]]) -> dict[str, Any]:
        calls.append((endpoint, params))
        return {"groups": [], "data": []}

    data, _ = rh.collect(fetch, "123", "production")
    assert set(data) == {"1h", "24h"}
    sessions = [
        dict(p) | {"fields": [v for k, v in p if k == "field"]} for e, p in calls if e == "sessions"
    ]
    assert all(s["project"] == "123" and s["environment"] == "production" for s in sessions)
    crash = [s for s in sessions if "crash_free_rate(session)" in s["fields"]]
    assert {s.get("groupBy") for s in crash} == {None, "release"}
    assert any(e == "events" for e, _ in calls)


def test_release_label_parsing_and_escaping() -> None:
    labels = rh.Release("ca.numo9.app@1.2.0+42").labels("1h")
    assert labels == {
        "release": "ca.numo9.app@1.2.0+42",
        "version": "1.2.0",
        "build": "42",
        "window": "1h",
    }
    odd = rh.Release('weird"name').labels("24h")
    assert odd["version"] == "unknown"
    text = rh.render({"24h": [rh.Release('weird"name', {"sum(session)": 1.0})]}, 0)
    assert 'release="weird\\"name"' in text


def test_timer_and_service_units() -> None:
    timer = (MOBILE / "numo9-mobile-health.timer").read_text(encoding="utf-8")
    assert "OnCalendar=*:0/5" in timer
    service = (MOBILE / "numo9-mobile-health.service").read_text(encoding="utf-8")
    assert "sentry_release_health.py" in service and "Type=oneshot" in service
    assert "EnvironmentFile=" in service  # the token never sits in the unit or the repository
