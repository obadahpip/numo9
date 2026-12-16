"""Generate the S-04-T08 Grafana dashboards as code.

    python infra/monitoring/grafana/build_dashboards.py           # write dashboards/*.json
    python infra/monitoring/grafana/build_dashboards.py --check   # CI: fail when out of date

Seven dashboards — Platform overview, API, Workers & queues, Database, Billing & payments,
Imports, Mobile release health (Y-04-T24) —
built from small panel helpers so every panel has the same shape: a ``${datasource}``
Prometheus variable (or ``${logs}`` for Loki), a unit, and thresholds at the SLO bounds of
docs/operations/slo.md. ``dashboards/payments.json`` (P-01-T18, Stripe Connect detail) is kept
as written by hand and provisioned with these.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

OUT = Path(__file__).resolve().parent / "dashboards"
PROM = {"type": "prometheus", "uid": "${datasource}"}
LOKI = {"type": "loki", "uid": "${logs}"}

# The SLO latency expressions (docs/operations/slo.md).
LATENCY = "django_http_requests_latency_seconds_by_view_method_bucket"
RESPONSES = "django_http_responses_total_by_status_view_method_total"


def p95(selector: str = "", window: str = "5m") -> str:
    inner = f"{LATENCY}{{{selector}}}" if selector else LATENCY
    return f"histogram_quantile(0.95, sum by (le) (rate({inner}[{window}])))"


ERROR_RATIO = (
    f'sum(rate({RESPONSES}{{status=~"5.."}}[5m])) / clamp_min(sum(rate({RESPONSES}[5m])), 1e-9)'
)


def _thresholds(steps: list[tuple[str, float | None]]) -> dict[str, Any]:
    return {
        "mode": "absolute",
        "steps": [{"color": color, "value": value} for color, value in steps],
    }


class Board:
    def __init__(self, uid: str, title: str, description: str, tags: list[str]) -> None:
        self.uid, self.title, self.description, self.tags = uid, title, description, tags
        self.panels: list[dict[str, Any]] = []
        self.x = self.y = 0
        self.row_height = 0
        self.uses_logs = False

    def _place(self, w: int, h: int) -> dict[str, int]:
        if self.x + w > 24:
            self.x, self.y = 0, self.y + self.row_height
            self.row_height = 0
        pos = {"x": self.x, "y": self.y, "w": w, "h": h}
        self.x += w
        self.row_height = max(self.row_height, h)
        return pos

    def _add(self, panel: dict[str, Any], w: int, h: int) -> None:
        panel["id"] = len(self.panels) + 1
        panel["gridPos"] = self._place(w, h)
        self.panels.append(panel)

    def stat(
        self,
        title: str,
        expr: str,
        unit: str,
        steps: list[tuple[str, float | None]],
        w: int = 4,
        decimals: int | None = None,
    ) -> None:
        defaults: dict[str, Any] = {"unit": unit, "thresholds": _thresholds(steps)}
        if decimals is not None:
            defaults["decimals"] = decimals
        self._add(
            {
                "type": "stat",
                "title": title,
                "datasource": PROM,
                "targets": [{"refId": "A", "expr": expr, "instant": True}],
                "fieldConfig": {"defaults": defaults},
                "options": {"colorMode": "background", "reduceOptions": {"calcs": ["lastNotNull"]}},
            },
            w,
            4,
        )

    def series(
        self,
        title: str,
        exprs: list[tuple[str, str]],
        unit: str,
        steps: list[tuple[str, float | None]] | None = None,
        w: int = 12,
        h: int = 8,
    ) -> None:
        defaults: dict[str, Any] = {"unit": unit}
        if steps:
            defaults["thresholds"] = _thresholds(steps)
            defaults["custom"] = {"thresholdsStyle": {"mode": "line"}}
        self._add(
            {
                "type": "timeseries",
                "title": title,
                "datasource": PROM,
                "targets": [
                    {"refId": chr(65 + i), "expr": expr, "legendFormat": legend}
                    for i, (expr, legend) in enumerate(exprs)
                ],
                "fieldConfig": {"defaults": defaults},
            },
            w,
            h,
        )

    def table(self, title: str, expr: str, unit: str, w: int = 12, h: int = 8) -> None:
        self._add(
            {
                "type": "table",
                "title": title,
                "datasource": PROM,
                "targets": [{"refId": "A", "expr": expr, "instant": True, "format": "table"}],
                "fieldConfig": {"defaults": {"unit": unit}},
            },
            w,
            h,
        )

    def logs(self, title: str, expr: str, w: int = 24, h: int = 10) -> None:
        self.uses_logs = True
        self._add(
            {
                "type": "logs",
                "title": title,
                "datasource": LOKI,
                "targets": [{"refId": "A", "expr": expr}],
                "options": {"showTime": True, "wrapLogMessage": True},
            },
            w,
            h,
        )

    def as_dict(self) -> dict[str, Any]:
        variables = [
            {"name": "datasource", "type": "datasource", "query": "prometheus", "label": "Metrics"}
        ]
        if self.uses_logs:
            variables.append(
                {"name": "logs", "type": "datasource", "query": "loki", "label": "Logs"}
            )
        return {
            "title": self.title,
            "uid": self.uid,
            "description": self.description,
            "schemaVersion": 39,
            "version": 1,
            "editable": False,
            "time": {"from": "now-6h", "to": "now"},
            "refresh": "1m",
            "tags": ["numo9", *self.tags],
            "templating": {"list": variables},
            "annotations": {"list": []},
            "links": [
                {"title": "SLOs and alert catalogue", "type": "link", "url": "/d/numo9-overview"}
            ],
            "panels": self.panels,
        }


GOOD, WARN, BAD = "green", "orange", "red"


def overview() -> Board:
    b = Board(
        "numo9-overview",
        "Numo9 — Platform overview",
        "SLOs at a glance (docs/operations/slo.md): availability, errors, latency, queues, alerts.",
        ["overview", "slo"],
    )
    b.stat(
        "Availability (30 d, SLO 99.5 %)",
        'avg_over_time(probe_success{job="blackbox-http"}[30d])',
        "percentunit",
        [(BAD, None), (WARN, 0.995), (GOOD, 0.998)],
        decimals=2,
    )
    b.stat("Error rate (SLO < 1 %)", ERROR_RATIO, "percentunit", [(GOOD, None), (BAD, 0.01)])
    b.stat("API p95 (SLO < 800 ms)", p95(), "s", [(GOOD, None), (BAD, 0.8)])
    b.stat("Report p95 (SLO < 3 s)", p95('view="report-run"'), "s", [(GOOD, None), (BAD, 3)])
    b.stat(
        "Dashboard p95 (SLO < 1.5 s)",
        p95('view=~"org-dashboard|practice-dashboard"'),
        "s",
        [(GOOD, None), (BAD, 1.5)],
    )
    b.stat(
        "Queue lag max (SLO < 60 s)",
        "max(numo9_job_queue_lag_seconds)",
        "s",
        [(GOOD, None), (BAD, 60)],
    )
    b.stat(
        "Alerts firing",
        'count(ALERTS{alertstate="firing", severity=~"critical|warning"}) or vector(0)',
        "none",
        [(GOOD, None), (WARN, 1), (BAD, 3)],
    )
    b.stat("Workers up", "sum(celery_worker_up)", "none", [(BAD, None), (GOOD, 1)])
    b.stat("Database up", "min(pg_up)", "none", [(BAD, None), (GOOD, 1)])
    b.stat(
        "Last base backup (age)",
        'time() - max(numo9_backup_last_success_timestamp_seconds{kind=~"full|diff"})',
        "s",
        [(GOOD, None), (BAD, 26 * 3600)],
    )
    b.stat(
        "Synthetic golden path",
        "min(numo9_synthetic_success)",
        "none",
        [(BAD, None), (GOOD, 1)],
    )
    b.stat(
        "Posting rate (entries/min)",
        "rate(numo9_journal_entries_posted_total[15m]) * 60",
        "none",
        [(GOOD, None)],
    )
    b.series(
        "Requests per second by status class",
        [(f'sum by (status) (rate({RESPONSES}{{status=~"{c}.."}}[5m]))', f"{c}xx") for c in "2345"],
        "reqps",
    )
    b.series(
        "Latency p95 vs SLOs",
        [
            (p95(), "API"),
            (p95('view="report-run"'), "reports"),
            (p95('view=~"org-dashboard|practice-dashboard"'), "dashboards"),
        ],
        "s",
        [(GOOD, None), (WARN, 0.8), (BAD, 3)],
    )
    return b


def api() -> Board:
    b = Board(
        "numo9-api",
        "Numo9 — API",
        "Django API traffic, errors and latency per view (django-prometheus) and the edge (Caddy).",
        ["api"],
    )
    b.series(
        "Requests per second by method",
        [("sum by (method) (rate(django_http_requests_total_by_method_total[5m]))", "{{method}}")],
        "reqps",
    )
    b.series(
        "5xx ratio (SLO < 1 %)",
        [(ERROR_RATIO, "5xx ratio")],
        "percentunit",
        [(GOOD, None), (BAD, 0.01)],
    )
    b.series(
        "Latency percentiles (all views)",
        [
            (
                f"histogram_quantile({q}, sum by (le) (rate({LATENCY}[5m])))",
                f"p{int(float(q) * 100)}",
            )
            for q in ("0.5", "0.95", "0.99")
        ],
        "s",
        [(GOOD, None), (BAD, 0.8)],
    )
    b.series(
        "Reports and dashboards p95",
        [
            (p95('view="report-run"'), "report-run"),
            (p95('view="report-export"'), "report-export"),
            (p95('view="org-dashboard"'), "org-dashboard"),
            (p95('view="practice-dashboard"'), "practice-dashboard"),
        ],
        "s",
        [(GOOD, None), (WARN, 1.5), (BAD, 3)],
    )
    b.table(
        "Slowest views (p95, last hour)",
        f"topk(10, histogram_quantile(0.95, sum by (le, view) (rate({LATENCY}[1h]))))",
        "s",
    )
    b.table(
        "Views returning 5xx (last hour)",
        f'topk(10, sum by (view) (increase({RESPONSES}{{status=~"5.."}}[1h])))',
        "none",
    )
    b.series(
        "Unhandled exceptions by type",
        [
            (
                "sum by (type) (rate(django_http_exceptions_total_by_type_total[5m]))",
                "{{type}}",
            )
        ],
        "ops",
    )
    b.series(
        "Edge (Caddy) requests by code",
        [("sum by (code) (rate(caddy_http_requests_total[5m]))", "{{code}}")],
        "reqps",
    )
    return b


def workers() -> Board:
    b = Board(
        "numo9-workers",
        "Numo9 — Workers & queues",
        "Celery workers, broker queues and Numo9 job runs (A-08).",
        ["workers"],
    )
    b.stat("Workers up", "sum(celery_worker_up)", "none", [(BAD, None), (GOOD, 1)])
    b.stat(
        "Oldest waiting job (SLO < 60 s)",
        "max(numo9_job_queue_lag_seconds)",
        "s",
        [(GOOD, None), (BAD, 60)],
    )
    b.stat("Jobs queued", 'sum(numo9_jobs{status="queued"})', "none", [(GOOD, None)])
    b.stat("Jobs running", 'sum(numo9_jobs{status="running"})', "none", [(GOOD, None)])
    b.stat("Jobs retrying", 'sum(numo9_jobs{status="retrying"})', "none", [(GOOD, None), (WARN, 1)])
    b.stat(
        "Task failures (1 h)",
        "sum(increase(celery_task_failed_total[1h]))",
        "none",
        [(GOOD, None), (WARN, 1), (BAD, 10)],
    )
    b.series(
        "Job queue lag by queue",
        [("numo9_job_queue_lag_seconds", "{{queue}}")],
        "s",
        [(GOOD, None), (BAD, 60)],
    )
    b.series(
        "Broker queue length",
        [("sum by (queue_name) (celery_queue_length)", "{{queue_name}}")],
        "none",
    )
    b.series(
        "Tasks succeeded / failed per minute",
        [
            ("sum(rate(celery_task_succeeded_total[5m])) * 60", "succeeded"),
            ("sum(rate(celery_task_failed_total[5m])) * 60", "failed"),
        ],
        "none",
    )
    b.series(
        "Task runtime p95 by task",
        [
            (
                "histogram_quantile(0.95, sum by (le, name) "
                "(rate(celery_task_runtime_bucket[15m])))",
                "{{name}}",
            )
        ],
        "s",
    )
    return b


def database() -> Board:
    b = Board(
        "numo9-database",
        "Numo9 — Database",
        "PostgreSQL (postgres_exporter), WAL archiving and backups, Redis and host disk.",
        ["database"],
    )
    b.stat("PostgreSQL up", "min(pg_up)", "none", [(BAD, None), (GOOD, 1)])
    b.stat(
        "Connections used",
        "sum(pg_stat_activity_count) / max(pg_settings_max_connections)",
        "percentunit",
        [(GOOD, None), (WARN, 0.8), (BAD, 0.95)],
    )
    b.stat(
        "Replica lag",
        "max(pg_replication_lag_seconds) or vector(0)",
        "s",
        [(GOOD, None), (BAD, 60)],
    )
    b.stat(
        "WAL archive age (RPO 5 min)",
        "max(numo9_pg_archiver_last_archive_age_seconds)",
        "s",
        [(GOOD, None), (BAD, 300)],
    )
    b.stat(
        "Backup verification",
        "min(numo9_backup_verify_success)",
        "none",
        [(BAD, None), (GOOD, 1)],
    )
    b.stat(
        "Disk free (min)",
        'min(node_filesystem_avail_bytes{fstype!~"tmpfs|overlay"} '
        '/ node_filesystem_size_bytes{fstype!~"tmpfs|overlay"})',
        "percentunit",
        [(BAD, None), (WARN, 0.05), (GOOD, 0.15)],
    )
    b.series(
        "Connections by state",
        [("sum by (state) (pg_stat_activity_count)", "{{state}}")],
        "none",
    )
    b.series(
        "Transactions per second",
        [
            ('sum(rate(pg_stat_database_xact_commit{datname="numo9"}[5m]))', "commits"),
            ('sum(rate(pg_stat_database_xact_rollback{datname="numo9"}[5m]))', "rollbacks"),
        ],
        "ops",
    )
    b.series(
        "Database size",
        [('pg_database_size_bytes{datname="numo9"}', "numo9")],
        "bytes",
    )
    b.series(
        "Redis memory used vs max",
        [
            ("redis_memory_used_bytes", "used"),
            ("redis_memory_max_bytes", "max"),
        ],
        "bytes",
    )
    b.series(
        "Backup age by kind",
        [("time() - numo9_backup_last_success_timestamp_seconds", "{{kind}}")],
        "s",
        [(GOOD, None), (BAD, 26 * 3600)],
    )
    b.series(
        "WAL archive age and failures",
        [
            ("numo9_pg_archiver_last_archive_age_seconds", "age"),
            ("increase(numo9_pg_archiver_failed_count[1h])", "failures (1 h)"),
        ],
        "s",
        [(GOOD, None), (BAD, 300)],
    )
    return b


def billing() -> Board:
    b = Board(
        "numo9-billing",
        "Numo9 — Billing & payments",
        "Subscription billing and dunning (U-04), online payments (P-01) and tax payments (P-06).",
        ["billing", "payments"],
    )
    b.stat(
        "Billing webhooks waiting",
        'numo9_webhook_processing_lag_seconds{source="billing"}',
        "s",
        [(GOOD, None), (BAD, 900)],
    )
    b.stat(
        "Connect webhooks waiting",
        'numo9_webhook_processing_lag_seconds{source="connect"}',
        "s",
        [(GOOD, None), (BAD, 900)],
    )
    b.stat(
        "Stripe failures (15 min)",
        "sum(increase(stripe_events_failed_total[15m]))",
        "none",
        [(GOOD, None), (BAD, 3)],
    )
    b.stat("In dunning", "numo9_dunning_queue", "none", [(GOOD, None), (WARN, 1)])
    b.stat(
        "Tax payments needing review",
        'sum(numo9_tax_payments{status=~"failed|needs_review"})',
        "none",
        [(GOOD, None), (WARN, 1)],
    )
    b.stat(
        "Public webhooks overdue",
        'numo9_webhook_processing_lag_seconds{source="public_api"}',
        "s",
        [(GOOD, None), (BAD, 1800)],
    )
    b.series(
        "Webhook processing lag by source",
        [("numo9_webhook_processing_lag_seconds", "{{source}}")],
        "s",
        [(GOOD, None), (WARN, 900), (BAD, 1800)],
    )
    b.series(
        "Stripe Connect lag p95",
        [('payments_webhook_lag_seconds{quantile="0.95"}', "{{stage}}")],
        "s",
    )
    b.series(
        "Dunning queue and steps taken",
        [
            ("numo9_dunning_queue", "past due"),
            ("increase(numo9_dunning_reminders_sent_total[1d])", "steps (24 h)"),
        ],
        "none",
    )
    b.series(
        "Tax payments by status",
        [("sum by (status) (numo9_tax_payments)", "{{status}}")],
        "none",
    )
    b.table("Tax payments by route and status", "numo9_tax_payments", "none")
    b.series(
        "Payment gateways by state",
        [("payments_gateways", "{{state}}")],
        "none",
    )
    return b


def imports() -> Board:
    b = Board(
        "numo9-imports",
        "Numo9 — Imports",
        "Import jobs (spreadsheets, bank statements, Xero migration): outcomes, duration, logs.",
        ["imports"],
    )
    for outcome, steps in (
        ("succeeded", [(GOOD, None)]),
        ("failed", [(GOOD, None), (BAD, 1)]),
        ("dead", [(GOOD, None), (BAD, 1)]),
    ):
        b.stat(
            f"Imports {outcome} (24 h)",
            f'sum(increase(numo9_import_jobs_total{{outcome="{outcome}"}}[24h]))',
            "none",
            steps,
            w=6,
        )
    b.stat(
        "Slowest import (24 h)",
        'max(numo9_import_job_duration_quantile_seconds{quantile="1"})',
        "s",
        [(GOOD, None), (WARN, 600), (BAD, 1800)],
        w=6,
    )
    b.series(
        "Import jobs per hour by outcome",
        [("sum by (outcome) (increase(numo9_import_jobs_total[1h]))", "{{outcome}}")],
        "none",
    )
    b.series(
        "Import duration (24 h window)",
        [
            ('numo9_import_job_duration_quantile_seconds{quantile="0.5"}', "p50 {{task}}"),
            ('numo9_import_job_duration_quantile_seconds{quantile="0.95"}', "p95 {{task}}"),
            ('numo9_import_job_duration_quantile_seconds{quantile="1"}', "max {{task}}"),
        ],
        "s",
    )
    b.series(
        "Spreadsheet import runs by status",
        [("numo9_import_runs", "{{status}}")],
        "none",
    )
    b.logs(
        "Import job logs (errors and warnings)",
        '{service=~"worker|backend"} | json | job_task=~"numo9.imports.*|numo9.banking'
        '.commit_statement_import|numo9.xero_import.*" | level=~"warning|error"',
    )
    return b


def mobile() -> Board:
    """Y-04-T24: release health of the Numo9 app from Sentry (infra/monitoring/mobile)."""
    b = Board(
        "numo9-mobile",
        "Numo9 — Mobile release health",
        "Crash-free sessions and users, ANR rate, app start and adoption by version of the Numo9 "
        "app (Sentry release health via the textfile exporter). Target: crash-free >= 99 %.",
        ["mobile"],
    )
    every = 'release="all",window="24h"'
    crash_free = [(BAD, None), (WARN, 0.99), (GOOD, 0.995)]
    b.stat(
        "Crash-free sessions (24 h)",
        f"numo9_mobile_crash_free_sessions_ratio{{{every}}}",
        "percentunit",
        crash_free,
        decimals=2,
    )
    b.stat(
        "Crash-free users (24 h)",
        f"numo9_mobile_crash_free_users_ratio{{{every}}}",
        "percentunit",
        crash_free,
        decimals=2,
    )
    b.stat(
        "ANR rate, Android (24 h)",
        f"numo9_mobile_anr_rate_ratio{{{every}}}",
        "percentunit",
        [(GOOD, None), (WARN, 0.0047), (BAD, 0.01)],
        decimals=2,
    )
    b.stat(
        "Cold start p75 (24 h)",
        f'numo9_mobile_app_start_seconds{{{every},kind="cold"}}',
        "s",
        [(GOOD, None), (WARN, 2.5), (BAD, 4)],
        decimals=2,
    )
    b.stat("Sessions (24 h)", f"numo9_mobile_sessions{{{every}}}", "none", [(GOOD, None)])
    b.stat(
        "Release-health data age",
        "time() - max(numo9_mobile_release_health_last_run_timestamp_seconds)",
        "s",
        [(GOOD, None), (WARN, 900), (BAD, 1800)],
    )
    b.series(
        "Crash-free sessions by release (last hour)",
        [
            ('numo9_mobile_crash_free_sessions_ratio{window="1h",release!="all"}', "{{release}}"),
            ('numo9_mobile_crash_free_sessions_ratio{window="1h",release="all"}', "all releases"),
        ],
        "percentunit",
        crash_free,
    )
    b.series(
        "Crash-free users by release (last hour)",
        [('numo9_mobile_crash_free_users_ratio{window="1h",release!="all"}', "{{release}}")],
        "percentunit",
        crash_free,
    )
    b.series(
        "Adoption by version (share of sessions, 24 h)",
        [
            (
                'sum by (version) (numo9_mobile_adoption_ratio{window="24h",release!="all"})',
                "{{version}}",
            )
        ],
        "percentunit",
    )
    b.series(
        "App start p75 by release (24 h)",
        [
            (
                'numo9_mobile_app_start_seconds{window="24h",release!="all",kind="cold"}',
                "cold {{release}}",
            ),
            (
                'numo9_mobile_app_start_seconds{window="24h",release!="all",kind="warm"}',
                "warm {{release}}",
            ),
        ],
        "s",
        [(GOOD, None), (WARN, 2.5)],
    )
    b.series(
        "ANR rate by release (24 h)",
        [('numo9_mobile_anr_rate_ratio{window="24h",release!="all"}', "{{release}}")],
        "percentunit",
        [(GOOD, None), (BAD, 0.0047)],
    )
    b.table(
        "Releases: crash-free sessions (24 h)",
        'numo9_mobile_crash_free_sessions_ratio{window="24h",release!="all"}',
        "percentunit",
    )
    b.table(
        "Mobile alerts firing",
        'ALERTS{alertname="NUMO9MobileCrashFreeLow",alertstate="firing"}',
        "none",
        w=24,
        h=6,
    )
    return b


BOARDS = {
    "platform-overview.json": overview,
    "api.json": api,
    "workers-queues.json": workers,
    "database.json": database,
    "billing-payments.json": billing,
    "imports.json": imports,
    "mobile-release-health.json": mobile,
}


def render() -> dict[str, str]:
    return {
        name: json.dumps(build().as_dict(), indent=2, ensure_ascii=False) + "\n"
        for name, build in BOARDS.items()
    }


def main(argv: list[str]) -> int:
    stale = []
    for name, text in render().items():
        path = OUT / name
        if "--check" in argv:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                stale.append(name)
        else:
            path.write_text(text, encoding="utf-8")
    if stale:
        print(f"Dashboards out of date (run build_dashboards.py): {', '.join(stale)}")
        return 1
    print("dashboards: " + ("up to date" if "--check" in argv else f"{len(BOARDS)} written"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
