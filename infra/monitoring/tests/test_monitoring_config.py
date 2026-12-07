"""Static checks of the monitoring stack configuration (S-04).

    python -m pytest -q infra/monitoring/tests        (needs pytest + PyYAML)

The production server doesn't exist yet (ADR-0002: bought at deployment), so the stack is
proved here as far as files can be: every file parses, every scrape target is a service of the
monitoring or the application Compose project, images are pinned, nothing is published on a
public interface, and the backend endpoints Prometheus scrapes exist in the URLconf. CI also
runs ``promtool check config`` / ``amtool check-config`` from the pinned images (ci.yml
``monitoring`` job).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
MON = ROOT / "infra" / "monitoring"
COMPOSE = MON / "docker-compose.monitoring.yml"
PROMETHEUS = MON / "prometheus" / "prometheus.yml"
APP_SERVICES = {"backend", "frontend", "caddy", "postgres", "pgbouncer", "redis", "worker", "beat"}


def load(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def compose() -> dict[str, Any]:
    return load(COMPOSE)


@pytest.fixture(scope="module")
def prometheus() -> dict[str, Any]:
    return load(PROMETHEUS)


def _jobs(prometheus: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {job["job_name"]: job for job in prometheus["scrape_configs"]}


def test_every_yaml_file_parses() -> None:
    files = [*MON.rglob("*.yml"), *MON.rglob("*.yaml")]
    assert len(files) >= 6
    for path in files:
        load(path)


def test_images_are_pinned(compose: dict[str, Any]) -> None:
    for name, service in compose["services"].items():
        image = service["image"]
        tag = image.rsplit(":", 1)[-1]
        assert ":" in image and tag not in {"latest", "main"}, f"{name}: pin {image}"
        assert re.match(r"v?\d+\.\d+", tag), f"{name}: {image} is not a version tag"


def test_nothing_is_published_on_a_public_interface(compose: dict[str, Any]) -> None:
    for name, service in compose["services"].items():
        for port in service.get("ports", []):
            assert str(port).startswith("127.0.0.1:"), f"{name} publishes {port}"


def test_the_exporters_s04_t04_asks_for_are_scraped(prometheus: dict[str, Any]) -> None:
    jobs = _jobs(prometheus)
    # django-prometheus, celery-exporter, postgres_exporter, redis_exporter, node_exporter, Caddy
    assert {"django", "celery", "postgres", "redis", "node", "caddy"} <= jobs.keys()
    assert {"numo9-business", "numo9-payments", "blackbox-http", "blackbox-tls"} <= jobs.keys()


def test_every_static_target_is_a_known_service(
    prometheus: dict[str, Any], compose: dict[str, Any]
) -> None:
    services = set(compose["services"]) | APP_SERVICES | {"localhost"}
    for job in prometheus["scrape_configs"]:
        for group in job.get("static_configs", []):
            for target in group["targets"]:
                host = target.split(":")[0]
                assert host in services, f"{job['job_name']}: unknown host {host}"


def test_backend_endpoints_need_the_token_and_exist(prometheus: dict[str, Any]) -> None:
    urls = (ROOT / "backend" / "numo9" / "urls.py").read_text(encoding="utf-8")
    for job in prometheus["scrape_configs"]:
        path = job.get("metrics_path", "/metrics")
        if not path.startswith("/metrics/"):
            continue
        assert f'path("{path.lstrip("/")}"' in urls, f"{path} is not routed"
        assert job["authorization"]["credentials_file"] == "/run/secrets/metrics_token"


def test_file_sd_targets_exist_and_parse(prometheus: dict[str, Any]) -> None:
    for job in prometheus["scrape_configs"]:
        for sd in job.get("file_sd_configs", []):
            for file in sd["files"]:
                local = MON / "prometheus" / Path(file).relative_to("/etc/prometheus")
                assert local.exists(), local
                groups = load(local)
                assert isinstance(groups, list)


def test_blackbox_modules_used_are_defined(prometheus: dict[str, Any]) -> None:
    modules = load(MON / "exporters" / "blackbox.yml")["modules"]
    for job in prometheus["scrape_configs"]:
        for module in job.get("params", {}).get("module", []):
            assert module in modules


def test_retention_is_set(compose: dict[str, Any]) -> None:
    command = compose["services"]["prometheus"]["command"]
    assert "--storage.tsdb.retention.time=30d" in command


# ---- logs (S-04-T06) ---------------------------------------------------------------------------


def test_loki_keeps_logs_90_days_and_deletes_older() -> None:
    loki = load(MON / "loki" / "loki.yml")
    assert loki["limits_config"]["retention_period"] == "2160h"
    assert loki["compactor"]["retention_enabled"] is True
    assert loki["compactor"]["delete_request_store"] == "filesystem"
    assert loki["limits_config"]["allow_structured_metadata"] is True
    assert loki["schema_config"]["configs"][0]["schema"] == "v13"


def test_alloy_ships_app_logs_with_ids_searchable_and_pii_masked(compose: dict[str, Any]) -> None:
    alloy = (MON / "alloy" / "config.alloy").read_text(encoding="utf-8")
    # The ids are structured metadata (searchable by org_id), not labels (cardinality).
    metadata = re.search(r"stage\.structured_metadata \{\s*values = \{([^}]*)\}", alloy)
    assert metadata
    for key in ("org_id", "request_id", "user_id", "job_id"):
        assert f"{key} =" in metadata.group(1)
    labels = re.search(r"stage\.labels \{\s*values = \{([^}]*)\}", alloy)
    assert labels and "org_id" not in labels.group(1)
    assert 'url = "http://loki:3100/loki/api/v1/push"' in alloy
    assert alloy.count("stage.replace") >= 2  # SIN and card shapes masked again
    assert {"loki", "alloy"} <= compose["services"].keys()
    assert alloy.count("{") == alloy.count("}")


def test_alloy_sin_mask_catches_the_test_value() -> None:
    alloy = (MON / "alloy" / "config.alloy").read_text(encoding="utf-8")
    patterns = [
        p.encode().decode("unicode_escape")
        for p in re.findall(r'expression = "((?:[^"\\]|\\.)*)"', alloy)
    ]
    line = '{"event": "x", "note": "SIN 046 454 286 card 4242 4242 4242 4242"}'
    for pattern in patterns:
        line = re.sub(pattern, "[REDACTED]", line)
    assert "046 454 286" not in line and "4242" not in line


# ---- traces (S-04-T07) -------------------------------------------------------------------------


def test_tempo_receives_otlp_http_and_keeps_a_week(compose: dict[str, Any]) -> None:
    tempo = load(MON / "tempo" / "tempo.yml")
    assert tempo["distributor"]["receivers"]["otlp"]["protocols"]["http"]["endpoint"].endswith(
        ":4318"
    )
    assert tempo["compactor"]["compaction"]["block_retention"] == "168h"
    assert "tempo" in compose["services"]
    assert not compose["services"]["tempo"].get("ports")  # Compose network only
