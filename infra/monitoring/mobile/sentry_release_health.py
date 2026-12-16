#!/usr/bin/env python3
"""Mobile release health from Sentry → Prometheus (Y-04-T24).

    sentry_release_health.py                # query Sentry, write $TEXTFILE_DIR/numo9_mobile.prom
    sentry_release_health.py --fixture DIR  # read Sentry responses from DIR (tests, alert drill)

Started every 5 minutes by numo9-mobile-health.timer, like the synthetic monitor (S-04-T11): the
result goes to node_exporter's textfile collector, so Prometheus, the Grafana dashboard
"Numo9 — Mobile release health" and the alert NUMO9MobileCrashFreeLow (RB-28) read it like any
other metric. Standard library only.

Environment: SENTRY_URL (default https://sentry.io), SENTRY_ORG, SENTRY_PROJECT_ID (numeric),
SENTRY_ENVIRONMENT (default production), SENTRY_AUTH_TOKEN or SENTRY_AUTH_TOKEN_FILE (scopes
org:read, project:read), TEXTFILE_DIR.

Metrics, for the windows 1h and 24h, per release (the 10 releases with most sessions) and for
release="all" (labels: release = ca.numo9.app@<version>+<build>, version, build, window):

    numo9_mobile_crash_free_sessions_ratio     crash-free sessions ÷ sessions (0–1)
    numo9_mobile_crash_free_users_ratio        crash-free users ÷ users (0–1)
    numo9_mobile_sessions                      sessions in the window
    numo9_mobile_users                         distinct users in the window
    numo9_mobile_adoption_ratio                the release's share of all sessions (0–1)
    numo9_mobile_anr_rate_ratio                Android ANR rate (sessions with an ANR, 0–1)
    numo9_mobile_app_start_seconds{kind=cold|warm}   p75 app start from performance data
    numo9_mobile_release_health_up             1 when the last run read Sentry, else 0
    numo9_mobile_release_health_last_run_timestamp_seconds

ANR and app start come from separate queries: when one of them fails, the crash-free metrics are
still written and the failure is logged (the dashboard shows "No data" for that panel).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

WINDOWS = ("1h", "24h")
TOP_RELEASES = 10
RELEASE_RE = re.compile(r"^(?P<app>[^@]+)@(?P<version>\d+\.\d+\.\d+)\+(?P<build>\d+)$")
TEXTFILE_NAME = "numo9_mobile.prom"
DEFAULT_TEXTFILE_DIR = "/var/lib/docker/volumes/numo9-node-textfile/_data"

Fetch = Callable[[str, list[tuple[str, str]]], dict[str, Any]]


@dataclass
class Release:
    name: str
    values: dict[str, float] = field(default_factory=dict)

    def labels(self, window: str) -> dict[str, str]:
        match = RELEASE_RE.match(self.name)
        version = match["version"] if match else ("all" if self.name == "all" else "unknown")
        build = match["build"] if match else ("all" if self.name == "all" else "unknown")
        return {"release": self.name, "version": version, "build": build, "window": window}


# ---- Sentry queries ---------------------------------------------------------------------------

SESSION_FIELDS = (
    "crash_free_rate(session)",
    "crash_free_rate(user)",
    "sum(session)",
    "count_unique(user)",
)


def sentry_fetch(base: str, org: str, token: str) -> Fetch:
    if not base.startswith("https://"):
        raise ValueError(f"SENTRY_URL must be https: {base!r}")

    def fetch(endpoint: str, params: list[tuple[str, str]]) -> dict[str, Any]:
        url = f"{base.rstrip('/')}/api/0/organizations/{org}/{endpoint}/?"
        request = urllib.request.Request(  # noqa: S310 (https checked above)
            url + urllib.parse.urlencode(params),
            headers={"Authorization": f"Bearer {token}", "User-Agent": "numo9-release-health"},
        )
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
            data: dict[str, Any] = json.loads(response.read().decode("utf-8"))
            return data

    return fetch


def fixture_fetch(directory: Path) -> Fetch:
    """Responses from files: ``<endpoint>-<window>[-grouped].json`` (see tests/fixtures)."""

    def fetch(endpoint: str, params: list[tuple[str, str]]) -> dict[str, Any]:
        query = dict(params)
        window = query.get("statsPeriod", "24h")
        kind = "anr" if "anr_rate()" in [v for k, v in params if k == "field"] else endpoint
        grouped = "-grouped" if query.get("groupBy") == "release" else ""
        path = directory / f"{kind}-{window}{grouped}.json"
        if not path.exists():
            raise FileNotFoundError(path)
        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        return data

    return fetch


def _base(project: str, environment: str, window: str) -> list[tuple[str, str]]:
    return [
        ("project", project),
        ("environment", environment),
        ("statsPeriod", window),
        ("interval", window),
    ]


def collect(
    fetch: Fetch, project: str, environment: str
) -> tuple[dict[str, list[Release]], list[str]]:
    """Per window: [all, top releases…]; and the warnings of optional queries that failed."""
    result: dict[str, list[Release]] = {}
    warnings: list[str] = []
    for window in WINDOWS:
        base = _base(project, environment, window)
        fields = [("field", f) for f in SESSION_FIELDS]
        totals = fetch("sessions", base + fields)
        grouped = fetch("sessions", base + fields + [("groupBy", "release")])
        overall = Release("all", _totals(totals))
        releases = [
            Release(str(g["by"].get("release", "")), _totals_of(g))
            for g in grouped.get("groups", [])
        ]
        releases = [r for r in releases if r.name]
        releases.sort(key=lambda r: r.values.get("sum(session)", 0.0), reverse=True)
        releases = releases[:TOP_RELEASES]
        total_sessions = overall.values.get("sum(session)", 0.0)
        for release in [overall, *releases]:
            sessions = release.values.get("sum(session)", 0.0)
            release.values["adoption"] = sessions / total_sessions if total_sessions else 0.0
        by_name = {r.name: r for r in [overall, *releases]}
        try:  # ANR rate (Android); optional
            anr = fetch("sessions", base + [("field", "anr_rate()"), ("groupBy", "release")])
            anr_total = fetch("sessions", base + [("field", "anr_rate()")])
            overall.values["anr"] = _num(_totals(anr_total).get("anr_rate()"))
            for g in anr.get("groups", []):
                name = str(g["by"].get("release", ""))
                if name in by_name:
                    by_name[name].values["anr"] = _num(_totals_of(g).get("anr_rate()"))
        except (urllib.error.URLError, FileNotFoundError, KeyError, ValueError) as exc:
            warnings.append(f"ANR rate ({window}) unavailable: {exc}")
        try:  # app start p75 from performance data; optional
            start = fetch(
                "events",
                [
                    ("project", project),
                    ("environment", environment),
                    ("statsPeriod", window),
                    ("field", "release"),
                    ("field", "p75(measurements.app_start_cold)"),
                    ("field", "p75(measurements.app_start_warm)"),
                    ("query", "event.type:transaction"),
                    ("per_page", "50"),
                ],
            )
            cold_all: list[tuple[float, float]] = []
            for row in start.get("data", []):
                name = str(row.get("release", ""))
                cold = row.get("p75(measurements.app_start_cold)")
                warm = row.get("p75(measurements.app_start_warm)")
                if name in by_name:
                    if cold is not None:
                        by_name[name].values["start_cold"] = float(cold) / 1000
                    if warm is not None:
                        by_name[name].values["start_warm"] = float(warm) / 1000
                if cold is not None and name in by_name:
                    cold_all.append(
                        (float(cold) / 1000, by_name[name].values.get("sum(session)", 0.0))
                    )
            if cold_all:  # session-weighted p75 across the top releases (an approximation)
                weight = sum(w for _, w in cold_all) or len(cold_all)
                overall.values["start_cold"] = sum(v * (w or 1) for v, w in cold_all) / weight
        except (urllib.error.URLError, FileNotFoundError, KeyError, ValueError) as exc:
            warnings.append(f"app start ({window}) unavailable: {exc}")
        result[window] = [overall, *releases]
    return result, warnings


def _num(value: Any) -> float:
    if value is None:
        raise ValueError("no value")
    return float(value)


def _totals(response: dict[str, Any]) -> dict[str, float]:
    groups = response.get("groups") or [{}]
    return _totals_of(groups[0])


def _totals_of(group: dict[str, Any]) -> dict[str, float]:
    return {k: float(v) for k, v in (group.get("totals") or {}).items() if v is not None}


# ---- Prometheus text format -------------------------------------------------------------------

METRICS = (
    (
        "numo9_mobile_crash_free_sessions_ratio",
        "crash_free_rate(session)",
        "Crash-free sessions ÷ sessions.",
    ),
    ("numo9_mobile_crash_free_users_ratio", "crash_free_rate(user)", "Crash-free users ÷ users."),
    ("numo9_mobile_sessions", "sum(session)", "Sessions in the window."),
    ("numo9_mobile_users", "count_unique(user)", "Distinct users in the window."),
    ("numo9_mobile_adoption_ratio", "adoption", "The release's share of all sessions."),
    ("numo9_mobile_anr_rate_ratio", "anr", "Android sessions with an ANR ÷ sessions."),
)


def _labels(labels: dict[str, str]) -> str:
    def esc(value: str) -> str:
        return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")

    return "{" + ",".join(f'{k}="{esc(v)}"' for k, v in labels.items()) + "}"


def render(data: dict[str, list[Release]] | None, now: float) -> str:
    lines: list[str] = []
    for metric, key, help_text in METRICS:
        lines += [f"# HELP {metric} {help_text}", f"# TYPE {metric} gauge"]
        for window, releases in (data or {}).items():
            for release in releases:
                if key in release.values:
                    lines.append(
                        f"{metric}{_labels(release.labels(window))} {release.values[key]:.6g}"
                    )
    lines += [
        "# HELP numo9_mobile_app_start_seconds p75 app start (cold / warm) from performance data.",
        "# TYPE numo9_mobile_app_start_seconds gauge",
    ]
    for window, releases in (data or {}).items():
        for release in releases:
            for kind in ("cold", "warm"):
                value = release.values.get(f"start_{kind}")
                if value is not None:
                    labels = {**release.labels(window), "kind": kind}
                    lines.append(f"numo9_mobile_app_start_seconds{_labels(labels)} {value:.6g}")
    lines += [
        "# HELP numo9_mobile_release_health_up 1 when the last run read Sentry, else 0.",
        "# TYPE numo9_mobile_release_health_up gauge",
        f"numo9_mobile_release_health_up {1 if data is not None else 0}",
        "# HELP numo9_mobile_release_health_last_run_timestamp_seconds When the last run finished.",
        "# TYPE numo9_mobile_release_health_last_run_timestamp_seconds gauge",
        f"numo9_mobile_release_health_last_run_timestamp_seconds {int(now)}",
    ]
    return "\n".join(lines) + "\n"


def write_atomically(directory: Path, text: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".numo9_mobile.", dir=directory)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(tmp, 0o644)
    target = directory / TEXTFILE_NAME
    os.replace(tmp, target)
    return target


def _token() -> str:
    path = os.environ.get("SENTRY_AUTH_TOKEN_FILE")
    if path:
        return Path(path).read_text(encoding="utf-8").strip()
    return os.environ.get("SENTRY_AUTH_TOKEN", "")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fixture", type=Path, help="read Sentry responses from this directory")
    parser.add_argument("--textfile-dir", type=Path, default=None)
    args = parser.parse_args(argv)
    directory = args.textfile_dir or Path(os.environ.get("TEXTFILE_DIR", DEFAULT_TEXTFILE_DIR))
    project = os.environ.get("SENTRY_PROJECT_ID", "0")
    environment = os.environ.get("SENTRY_ENVIRONMENT", "production")
    if args.fixture:
        fetch = fixture_fetch(args.fixture)
    else:
        org, token = os.environ.get("SENTRY_ORG", ""), _token()
        if not org or not token or project == "0":
            print(
                "release-health: SENTRY_ORG, SENTRY_PROJECT_ID and a token are required",
                file=sys.stderr,
            )
            write_atomically(directory, render(None, time.time()))
            return 2
        fetch = sentry_fetch(os.environ.get("SENTRY_URL", "https://sentry.io"), org, token)
    try:
        data, warnings = collect(fetch, project, environment)
    except (urllib.error.URLError, FileNotFoundError, KeyError, ValueError, TimeoutError) as exc:
        print(f"release-health: Sentry query failed: {exc}", file=sys.stderr)
        write_atomically(directory, render(None, time.time()))
        return 1
    for warning in warnings:
        print(f"release-health: {warning}", file=sys.stderr)
    path = write_atomically(directory, render(data, time.time()))
    overall = data["24h"][0].values
    print(
        f"release-health: wrote {path} — 24 h crash-free sessions "
        f"{overall.get('crash_free_rate(session)', float('nan')):.4f}, "
        f"{len(data['24h']) - 1} release(s)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
