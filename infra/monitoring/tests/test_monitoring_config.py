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

import json
import re
import sys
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


# ---- dashboards (S-04-T08) ---------------------------------------------------------------------

GRAFANA = MON / "grafana"
DASHBOARDS = sorted((GRAFANA / "dashboards").glob("*.json"))
REQUIRED_DASHBOARDS = {
    "numo9-overview": "Platform overview",
    "numo9-api": "API",
    "numo9-workers": "Workers & queues",
    "numo9-database": "Database",
    "numo9-billing": "Billing & payments",
    "numo9-imports": "Imports",
    "numo9-mobile": "Mobile release health",
}
# A subset of Grafana's dashboard model: what provisioning needs and what the review relies on.
DASHBOARD_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["title", "uid", "schemaVersion", "panels", "templating", "time"],
    "properties": {
        "uid": {"type": "string", "pattern": "^numo9-[a-z-]+$", "maxLength": 40},
        "title": {"type": "string", "pattern": "^Numo9 — "},
        "schemaVersion": {"type": "integer", "minimum": 36},
        "templating": {
            "type": "object",
            "required": ["list"],
            "properties": {
                "list": {
                    "type": "array",
                    "items": {"type": "object", "required": ["name", "type", "query"]},
                }
            },
        },
        "panels": {
            "type": "array",
            "minItems": 4,
            "items": {
                "type": "object",
                "required": ["id", "type", "title", "gridPos", "datasource", "targets"],
                "properties": {
                    "id": {"type": "integer", "minimum": 1},
                    "type": {"enum": ["stat", "timeseries", "table", "logs", "gauge", "bargauge"]},
                    "gridPos": {
                        "type": "object",
                        "required": ["x", "y", "w", "h"],
                        "properties": {
                            "x": {"type": "integer", "minimum": 0, "maximum": 23},
                            "w": {"type": "integer", "minimum": 1, "maximum": 24},
                        },
                    },
                    "datasource": {
                        "type": "object",
                        "required": ["type", "uid"],
                        "properties": {"uid": {"enum": ["${datasource}", "${logs}"]}},
                    },
                    "targets": {
                        "type": "array",
                        "minItems": 1,
                        "items": {"type": "object", "required": ["refId", "expr"]},
                    },
                },
            },
        },
    },
}
# Metrics a PromQL expression may use: the backend's own endpoints, the exporters of S-04-T04,
# the node textfile collector (backups S-05, synthetic checks S-04-T11) and Prometheus' ALERTS.
EXPORTER_PREFIXES = (
    "django_http_",
    "celery_",
    "pg_",
    "redis_",
    "node_",
    "caddy_",
    "probe_",
    "payments_",
    "stripe_events_",
    "numo9_pg_archiver_",
    "numo9_backup_",
    "numo9_synthetic_",
    "numo9_test_alert_",
    "numo9_mobile_",
)
PROMQL_WORDS = {
    "histogram_quantile", "avg_over_time", "max_over_time", "min_over_time", "clamp_min",
    "label_replace", "count_over_time", "sum_over_time", "absent_over_time", "last_over_time",
}  # fmt: skip


def backend_metric_names() -> set[str]:
    sources = [
        ROOT / "backend" / "numo9" / "ops" / "business.py",
        ROOT / "backend" / "numo9" / "payments" / "metrics.py",
    ]
    names: set[str] = set()
    for source in sources:
        text = source.read_text(encoding="utf-8")
        for name in re.findall(r'"(numo9_[a-z0-9_]+|payments_[a-z_]+|stripe_[a-z_]+)"', text):
            names |= {name, f"{name}_total", f"{name}_sum", f"{name}_count"}
    return names


def metric_names(expr: str) -> set[str]:
    stripped = re.sub(r"\{[^}]*\}", "", expr)  # label matchers
    stripped = re.sub(r"\b(?:by|without|on|ignoring)\s*\([^)]*\)", "", stripped)  # groupings
    stripped = re.sub(r"\[[^\]]*\]", "", stripped)  # ranges
    words = set(re.findall(r"\b[a-zA-Z_:][a-zA-Z0-9_:]*\b", stripped))
    return {w for w in words if "_" in w and w not in PROMQL_WORDS}


def test_the_six_dashboards_exist_and_are_generated_from_code() -> None:
    import subprocess

    uids = {json.loads(p.read_text(encoding="utf-8"))["uid"] for p in DASHBOARDS}
    assert set(REQUIRED_DASHBOARDS) <= uids
    result = subprocess.run(
        [sys.executable, str(GRAFANA / "build_dashboards.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize("path", DASHBOARDS, ids=lambda p: p.name)
def test_dashboard_matches_the_schema_and_uses_known_metrics(path: Path) -> None:
    jsonschema = pytest.importorskip("jsonschema")
    board = json.loads(path.read_text(encoding="utf-8"))
    jsonschema.validate(board, DASHBOARD_SCHEMA)
    ids = [panel["id"] for panel in board["panels"]]
    assert len(ids) == len(set(ids)), "panel ids must be unique"
    variables = {v["name"] for v in board["templating"]["list"]}
    known = backend_metric_names()
    for panel in board["panels"]:
        assert panel["datasource"]["uid"].strip("${}") in variables
        assert panel["gridPos"]["x"] + panel["gridPos"]["w"] <= 24
        for target in panel["targets"]:
            expr = target["expr"]
            assert expr.count("(") == expr.count(")"), expr
            assert expr.count("{") == expr.count("}"), expr
            if panel["datasource"]["type"] != "prometheus":
                continue
            for name in metric_names(expr):
                assert name in known or name.startswith(EXPORTER_PREFIXES) or name == "ALERTS", (
                    f"{path.name} · {panel['title']}: unknown metric {name}"
                )


def test_grafana_provisioning_points_at_the_stack(compose: dict[str, Any]) -> None:
    datasources = load(GRAFANA / "provisioning" / "datasources" / "datasources.yml")["datasources"]
    for source in datasources:
        host = source["url"].split("//")[1].split(":")[0]
        assert host in compose["services"], source["name"]
    assert {s["uid"] for s in datasources} >= {"prometheus", "loki", "tempo"}
    providers = load(GRAFANA / "provisioning" / "dashboards" / "dashboards.yml")["providers"]
    assert providers[0]["options"]["path"] == "/var/lib/grafana/dashboards"
    assert providers[0]["allowUiUpdates"] is False
    grafana = compose["services"]["grafana"]
    assert "./grafana/dashboards:/var/lib/grafana/dashboards:ro" in grafana["volumes"]
    assert grafana["environment"]["GF_AUTH_ANONYMOUS_ENABLED"] == "false"


# ---- alert rules (S-04-T09) --------------------------------------------------------------------

RULES = MON / "prometheus" / "rules"
SLO = ROOT / "docs" / "operations" / "slo.md"


def _checker() -> Any:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "check_alert_rules", ROOT / "tools" / "ci" / "check_alert_rules.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look their module up
    spec.loader.exec_module(module)
    return module


def test_rules_pass_the_linter_and_match_the_catalogue() -> None:
    checker = _checker()
    assert checker.check(RULES, SLO) == []
    rules, _ = checker.load_rules(RULES)
    assert len(rules) == 28
    # The alert classes S-04-T09 lists, each present.
    names = {rule.alert for rule in rules}
    for fragment in (
        "ApiDown", "ErrorRate", "Latency", "QueueLag", "PostgresConnections", "ReplicaLag",
        "DiskSpace", "RedisMemory", "BackupTooOld", "CertificateExpiring", "StripeWebhook",
        "TaxPaymentProvider", "ImportFailures", "Watchdog", "MobileCrashFree",
    ):  # fmt: skip
        assert any(fragment in name for name in names), fragment


def test_prometheus_loads_the_rules_directory(prometheus: dict[str, Any]) -> None:
    assert "/etc/prometheus/rules/*.yml" in prometheus["rule_files"]


def test_every_rule_uses_known_metrics() -> None:
    checker = _checker()
    rules, _ = checker.load_rules(RULES)
    known = backend_metric_names()
    for rule in rules:
        for name in metric_names(rule.expr):
            assert name in known or name.startswith(EXPORTER_PREFIXES) or name == "up", (
                f"{rule.alert}: unknown metric {name}"
            )


def test_every_rule_message_names_metric_threshold_duration_and_runbook() -> None:
    rules = [r for g in load(RULES / "numo9.yml")["groups"] for r in g["rules"]]
    for rule in rules:
        notes = rule["annotations"]
        assert notes["metric"] and notes["threshold"] and notes["duration"] == rule["for"]
        assert notes["runbook_url"] == rule["labels"]["runbook_url"]
        assert notes["runbook_url"].startswith(
            "https://github.com/obadahpip/numo9/blob/main/docs/operations/alerts.md#rb-"
        )


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda r: r["labels"].pop("runbook_url"), "missing label 'runbook_url'"),
        (lambda r: r["labels"].update(severity="page"), "severity 'page'"),
        (lambda r: r.update({"for": "five minutes"}), "'for' must be a duration"),
        (lambda r: r.update(expr="sum(rate(x[5m])"), "unbalanced brackets"),
        (lambda r: r["annotations"].pop("threshold"), "missing annotation 'threshold'"),
        (lambda r: r["labels"].update(runbook_url="https://x.example/a#rb-99"), "does not point"),
        (lambda r: r.update(alert="NUMO9Unlisted"), "not in the alert catalogue"),
    ],
)
def test_the_linter_refuses_a_broken_rule(tmp_path: Path, change: Any, message: str) -> None:
    data = load(RULES / "numo9.yml")
    change(data["groups"][0]["rules"][0])
    (tmp_path / "rules.yml").write_text(yaml.safe_dump(data), encoding="utf-8")
    errors = _checker().check(tmp_path, SLO)
    assert any(message in error for error in errors), errors


# ---- alert routing (S-04-T10) ------------------------------------------------------------------

AM = MON / "alertmanager"
RECIPIENTS = {
    "ALERT_SMTP_HOST": "smtp.example.invalid:587",
    "ALERT_EMAIL_FROM": "alerts@example.invalid",
    "ALERT_SMTP_USER": "alerts",
    "ALERT_EMAIL_CRITICAL": "oncall@example.invalid, owner@example.invalid",
    "ALERT_EMAIL_ONCALL": "oncall@example.invalid",
}
MATCHER_RE = re.compile(r'^\s*(\w+)\s*(=~|!~|!=|=)\s*"(.*)"\s*$')


def render_alertmanager(tmp_path: Path, env: dict[str, str]) -> Any:
    import shutil
    import subprocess

    work = tmp_path / "am"
    shutil.copytree(AM, work)
    result = subprocess.run(
        ["bash", str(work / "render.sh")],
        env={"PATH": "/usr/bin:/bin", **env},
        capture_output=True,
        text=True,
        check=False,
    )
    return result, work / "alertmanager.yml"


def _matches(matchers: list[str], labels: dict[str, str]) -> bool:
    for matcher in matchers:
        found = MATCHER_RE.match(matcher)
        assert found, f"bad matcher {matcher!r}"
        name, op, value = found.groups()
        actual = labels.get(name, "")
        ok = {
            "=": actual == value,
            "!=": actual != value,
            "=~": re.fullmatch(value, actual) is not None,
            "!~": re.fullmatch(value, actual) is None,
        }[op]
        if not ok:
            return False
    return True


def routes(config: dict[str, Any], labels: dict[str, str]) -> list[str]:
    """Alertmanager's routing for these flat routes: matching children in order, stopping at the
    first one without ``continue``; the root's receiver when none stopped."""
    receivers: list[str] = []
    for child in config["route"].get("routes", []):
        if _matches(child.get("matchers", []), labels):
            receivers.append(str(child["receiver"]))
            if not child.get("continue", False):
                return receivers
    return [*receivers, str(config["route"]["receiver"])]


def route(config: dict[str, Any], labels: dict[str, str]) -> str:
    """The notifying receiver (the console's incident recorder aside)."""
    return [r for r in routes(config, labels) if r != "numo9-console"][-1]


def inhibited(config: dict[str, Any], target: dict[str, str], source: dict[str, str]) -> bool:
    for rule in config["inhibit_rules"]:
        if (
            _matches(rule["source_matchers"], source)
            and _matches(rule["target_matchers"], target)
            and all(source.get(k) == target.get(k) for k in rule.get("equal", []))
        ):
            return True
    return False


@pytest.fixture
def alertmanager(tmp_path: Path) -> dict[str, Any]:
    result, rendered = render_alertmanager(tmp_path, RECIPIENTS)
    assert result.returncode == 0, result.stderr
    return load(rendered)


def test_render_fills_recipients_and_keeps_templates(tmp_path: Path) -> None:
    result, rendered = render_alertmanager(tmp_path, RECIPIENTS)
    assert result.returncode == 0, result.stderr
    text = rendered.read_text(encoding="utf-8")
    assert "${" not in text
    assert "oncall@example.invalid, owner@example.invalid" in text
    assert '{{ template "numo9.subject" . }}' in text  # Alertmanager's own syntax untouched


def test_render_refuses_without_recipients(tmp_path: Path) -> None:
    env = dict(RECIPIENTS)
    env.pop("ALERT_EMAIL_CRITICAL")
    result, rendered = render_alertmanager(tmp_path, env)
    assert result.returncode == 1
    assert "ALERT_EMAIL_CRITICAL" in result.stderr
    assert not rendered.exists()


def test_every_rule_routes_by_severity(alertmanager: dict[str, Any]) -> None:
    expected = {"critical": "critical", "warning": "oncall-email", "info": "drill"}
    rules = [r for g in load(RULES / "numo9.yml")["groups"] for r in g["rules"]]
    for rule in rules:
        labels = {"alertname": rule["alert"], **rule["labels"]}
        receiver = route(alertmanager, labels)
        if rule["alert"] == "NUMO9Watchdog":
            assert receiver == "heartbeat"
        else:
            assert receiver == expected[rule["labels"]["severity"]], rule["alert"]


def test_dead_mans_switch_pings_every_minute(alertmanager: dict[str, Any]) -> None:
    heartbeat = next(r for r in alertmanager["route"]["routes"] if r["receiver"] == "heartbeat")
    assert heartbeat["repeat_interval"] == "1m" and heartbeat["group_interval"] == "1m"
    receiver = next(r for r in alertmanager["receivers"] if r["name"] == "heartbeat")
    assert receiver["webhook_configs"][0]["url_file"] == "/run/secrets/heartbeat_url"


def test_grouping_and_repeat_intervals(alertmanager: dict[str, Any]) -> None:
    assert alertmanager["route"]["group_by"] == ["alertname", "service"]
    critical = next(r for r in alertmanager["route"]["routes"] if r["receiver"] == "critical")
    assert critical["repeat_interval"] == "1h"
    assert alertmanager["route"]["repeat_interval"] == "4h"


def test_critical_goes_to_two_channels(alertmanager: dict[str, Any]) -> None:
    critical = next(r for r in alertmanager["receivers"] if r["name"] == "critical")
    assert (
        critical["email_configs"] and critical["webhook_configs"]
    )  # a muted mailbox can't hide it


def test_inhibition(alertmanager: dict[str, Any]) -> None:
    down = {"alertname": "NUMO9ApiDown", "severity": "critical", "service": "api"}
    for name in ("NUMO9ErrorRateHigh", "NUMO9ApiLatencyHigh", "NUMO9ReportLatencyHigh"):
        assert inhibited(alertmanager, {"alertname": name, "severity": "warning"}, down)
    db_down = {"alertname": "NUMO9PostgresDown", "severity": "critical", "service": "database"}
    lag = {"alertname": "NUMO9PostgresReplicaLagHigh", "severity": "warning", "service": "database"}
    assert inhibited(alertmanager, lag, db_down)
    disk_low = {"alertname": "NUMO9DiskSpaceLow", "instance": "a", "mountpoint": "/"}
    disk_crit = {"alertname": "NUMO9DiskSpaceCritical", "instance": "a", "mountpoint": "/"}
    assert inhibited(alertmanager, disk_low, disk_crit)
    other_mount = {**disk_low, "mountpoint": "/var"}
    assert not inhibited(alertmanager, other_mount, disk_crit)
    # A critical never silences an unrelated service's warning.
    queue = {"alertname": "NUMO9QueueLagHigh", "severity": "warning", "service": "workers"}
    assert not inhibited(alertmanager, queue, db_down)
    # The watchdog is never inhibited.
    watchdog = {"alertname": "NUMO9Watchdog", "severity": "none", "service": "monitoring"}
    for source in (down, db_down):
        assert not inhibited(alertmanager, watchdog, source)


def test_receivers_exist_and_secret_files_are_mounted(
    alertmanager: dict[str, Any], compose: dict[str, Any]
) -> None:
    names = {r["name"] for r in alertmanager["receivers"]}
    routes = [alertmanager["route"], *alertmanager["route"]["routes"]]
    assert {r["receiver"] for r in routes} <= names
    mounted = {s["target"] for s in compose["services"]["alertmanager"]["secrets"]}
    text = (AM / "alertmanager.yml.tmpl").read_text(encoding="utf-8")
    for path in re.findall(r"/run/secrets/[a-z_]+", text):
        assert path in mounted, path
    assert "alertmanager:9093" in str(load(PROMETHEUS)["alerting"])


def test_message_template_names_metric_threshold_duration_runbook() -> None:
    template = (AM / "templates" / "numo9.tmpl").read_text(encoding="utf-8")
    for name in ("numo9.subject", "numo9.text", "numo9.html"):
        assert f'define "{name}"' in template
    for field in ("metric", "threshold", "duration", "runbook_url"):
        assert f".Annotations.{field}" in template
    assert template.count("{{") == template.count("}}")


# ---- synthetic golden path (S-04-T11) ----------------------------------------------------------

SYNTHETIC = MON / "synthetic"


def test_synthetic_runner_writes_the_metrics_the_alert_reads(tmp_path: Path) -> None:
    import subprocess

    result = subprocess.run(
        ["bash", str(SYNTHETIC / "run-golden-path.sh")],
        env={"PATH": "/usr/bin:/bin", "TEXTFILE_DIR": str(tmp_path), "SYNTHETIC_CMD": "false"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    text = (tmp_path / "numo9_synthetic.prom").read_text(encoding="utf-8")
    parser = pytest.importorskip("prometheus_client.parser")
    samples = {
        s.name: s for family in parser.text_string_to_metric_families(text) for s in family.samples
    }
    assert samples["numo9_synthetic_success"].value == 0
    assert samples["numo9_synthetic_success"].labels == {"check": "golden-path"}
    assert "numo9_synthetic_last_run_timestamp_seconds" in samples
    rule = next(
        r
        for g in load(RULES / "numo9.yml")["groups"]
        for r in g["rules"]
        if r["alert"] == "NUMO9SyntheticGoldenPathFailing"
    )
    for name in ("numo9_synthetic_success", "numo9_synthetic_last_run_timestamp_seconds"):
        assert name in rule["expr"]


def test_synthetic_timer_runs_every_five_minutes() -> None:
    timer = (SYNTHETIC / "numo9-synthetic.timer").read_text(encoding="utf-8")
    assert "OnCalendar=*:0/5" in timer
    service = (SYNTHETIC / "numo9-synthetic.service").read_text(encoding="utf-8")
    assert "run-golden-path.sh" in service and "Type=oneshot" in service
    spec = (ROOT / "frontend" / "synthetic" / "golden-path.spec.ts").read_text(encoding="utf-8")
    for step in ("sign in", "dashboard", "trial balance", "trial_balance"):
        assert step in spec


def test_every_alert_but_the_watchdog_is_recorded_for_the_console(
    alertmanager: dict[str, Any],
) -> None:
    rules = [r for g in load(RULES / "numo9.yml")["groups"] for r in g["rules"]]
    for rule in rules:
        receivers = routes(alertmanager, {"alertname": rule["alert"], **rule["labels"]})
        if rule["alert"] == "NUMO9Watchdog":
            assert receivers == ["heartbeat"]
        else:
            assert receivers[0] == "numo9-console" and len(receivers) == 2, rule["alert"]
    console = next(r for r in alertmanager["receivers"] if r["name"] == "numo9-console")
    hook = console["webhook_configs"][0]
    assert hook["url"] == "http://backend:8000/webhooks/alertmanager"
    assert hook["send_resolved"] is True
    urls = (ROOT / "backend" / "numo9" / "urls.py").read_text(encoding="utf-8")
    assert 'path("webhooks/alertmanager"' in urls


# ---- alert drill (S-04-T13) --------------------------------------------------------------------


def test_drill_covers_every_alert_class_the_card_names() -> None:
    script = (MON / "drill" / "alert_drill.sh").read_text(encoding="utf-8")
    rules = {r["alert"] for g in load(RULES / "numo9.yml")["groups"] for r in g["rules"]}
    for alert in (
        "NUMO9TestAlert", "NUMO9CeleryWorkersDown", "NUMO9PostgresDown",
        "NUMO9CertificateExpiringSoon",
    ):  # fmt: skip
        assert alert in script and alert in rules
    assert "stop alertmanager" in script  # heartbeat / dead-man's switch
    tls = load(MON / "exporters" / "blackbox.yml")["modules"]["tls_connect"]["tcp"]
    assert tls["tls_config"]["insecure_skip_verify"] is True  # an expired cert still reports


# ---- every alert has a runbook entry (S-04-T14) ------------------------------------------------

RUNBOOK = ROOT / "docs" / "operations" / "alerts.md"


def _runbook_checker() -> Any:
    import importlib.util

    _checker()  # check_alert_runbooks imports check_alert_rules
    spec = importlib.util.spec_from_file_location(
        "check_alert_runbooks", ROOT / "tools" / "ci" / "check_alert_runbooks.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_every_alert_rule_has_its_runbook_entry() -> None:
    checker = _runbook_checker()
    assert checker.check(RULES, RUNBOOK) == []
    assert len(checker.entries(RUNBOOK.read_text(encoding="utf-8"))) == 28


def _broken(tmp_path: Path, old: str, new: str) -> Path:
    text = RUNBOOK.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "alerts.md"
    path.write_text(text.replace(old, new), encoding="utf-8")
    return path


def test_ci_fails_on_a_missing_entry(tmp_path: Path) -> None:
    runbook = _broken(tmp_path, "## RB-09 · NUMO9PostgresDown { #rb-09 }", "## Postgres down")
    errors = _runbook_checker().check(RULES, runbook)
    assert any("NUMO9PostgresDown: no runbook entry" in e for e in errors), errors


def test_ci_fails_on_an_entry_for_another_alert(tmp_path: Path) -> None:
    runbook = _broken(tmp_path, "RB-09 · NUMO9PostgresDown", "RB-09 · NUMO9DatabaseDown")
    errors = _runbook_checker().check(RULES, runbook)
    assert any("entry #rb-09 is headed 'NUMO9DatabaseDown'" in e for e in errors), errors


def test_ci_fails_on_an_empty_entry_or_an_orphan(tmp_path: Path) -> None:
    text = RUNBOOK.read_text(encoding="utf-8")
    path = tmp_path / "alerts.md"
    path.write_text(text + "\n## RB-99 · NUMO9Gone { #rb-99 }\n\nNothing.\n", encoding="utf-8")
    errors = _runbook_checker().check(RULES, path)
    assert any("#rb-99 (NUMO9Gone) has no alert rule" in e for e in errors), errors
    gutted = _broken(tmp_path, "- **Means:** the read replica is more than 60 s behind", "- lag")
    errors = _runbook_checker().check(RULES, gutted)
    assert any("NUMO9PostgresReplicaLagHigh: entry #rb-11 needs" in e for e in errors), errors


def test_ci_runs_the_runbook_check() -> None:
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "python tools/ci/check_alert_runbooks.py" in workflow
