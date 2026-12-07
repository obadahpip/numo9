"""Nightly scale trend (S-05-T13): add one night's k6 summaries to the history and draw the trend.

    python tools/perf/scale_trend.py RESULTS_DIR HISTORY_JSON OUT_DIR [--commit SHA] [--date ISO]

- RESULTS_DIR: the ``--summary-export`` files of tests/perf/run-scale.sh (scale-reports.json,
  scale-directory.json, scale-dashboard.json, scale-concurrency.json);
- HISTORY_JSON: the history so far (created when missing), kept to the last 120 nights;
- OUT_DIR: ``trend.svg`` (one line per measure, its target as a dashed line) and ``summary.md``
  (tonight vs target and vs the previous night) — the job posts the summary to the run page.

Only the standard library: it runs in CI before anything is installed. The exit status is 0;
the k6 thresholds decide whether the nightly job fails.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

#: measure → (summary file, k6 metric, target in ms, label)
MEASURES: dict[str, tuple[str, str, float, str]] = {
    "report_p95": ("scale-reports", "http_req_duration{endpoint:report}", 3000, "Reports p95"),
    "directory_p95": (
        "scale-directory",
        "http_req_duration{endpoint:directory}",
        300,
        "Directory p95",
    ),
    "practice_dashboard_p95": (
        "scale-dashboard",
        "http_req_duration{endpoint:practice-dashboard}",
        1500,
        "Practice dashboard p95",
    ),
    "org_dashboard_p95": ("scale-dashboard", "page_load", 1500, "Organisation home p95"),
    "concurrent_report_p95": (
        "scale-concurrency",
        "http_req_duration{endpoint:report}",
        3000,
        "Reports p95, 50 users/org",
    ),
}
KEEP = 120
COLOURS = ("#2a6f97", "#c44536", "#6a994e", "#bc6c25", "#7b2cbf")


def p95(summary: dict[str, Any], metric: str) -> float | None:
    values = summary.get("metrics", {}).get(metric)
    if not isinstance(values, dict):
        return None
    found = values.get("p(95)", values.get("values", {}).get("p(95)"))
    return round(float(found), 1) if isinstance(found, int | float) else None


def read_night(results: Path) -> dict[str, float | None]:
    night: dict[str, float | None] = {}
    for key, (file, metric, _target, _label) in MEASURES.items():
        path = results / f"{file}.json"
        summary = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        night[key] = p95(summary, metric)
    return night


def add_night(
    history: list[dict[str, Any]], night: dict[str, float | None], date: str, commit: str
) -> list[dict[str, Any]]:
    return [*history, {"date": date, "commit": commit, "p95_ms": night}][-KEEP:]


def summary_markdown(history: list[dict[str, Any]]) -> str:
    latest = history[-1]
    previous = history[-2] if len(history) > 1 else None
    lines = [
        f"## Nightly scale run — {latest['date']} ({latest['commit'][:8] or 'local'})",
        "",
        "| Measure | Tonight (p95) | Target | Status | vs previous night |",
        "|---|---|---|---|---|",
    ]
    for key, (_file, _metric, target, label) in MEASURES.items():
        value = latest["p95_ms"].get(key)
        before = previous["p95_ms"].get(key) if previous else None
        if value is None:
            lines.append(f"| {label} | — | < {target:.0f} ms | no data | — |")
            continue
        status = "✅ met" if value < target else "❌ missed"
        delta = "—" if before is None else f"{value - before:+.0f} ms"
        lines.append(f"| {label} | {value:.0f} ms | < {target:.0f} ms | {status} | {delta} |")
    lines += ["", "![trend](trend.svg)", ""]
    return "\n".join(lines)


def trend_svg(history: list[dict[str, Any]], width: int = 900, height: int = 360) -> str:
    left, right, top, bottom = 60, 220, 20, 40
    plot_w, plot_h = width - left - right, height - top - bottom
    values = [
        v for night in history for v in night["p95_ms"].values() if isinstance(v, int | float)
    ]
    top_value = max([*values, *(m[2] for m in MEASURES.values())]) * 1.1 or 1.0
    count = max(len(history) - 1, 1)

    def x(i: int) -> float:
        return left + plot_w * i / count

    def y(v: float) -> float:
        return top + plot_h * (1 - v / top_value)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="Nightly scale p95 trend">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}" '
        'stroke="#888"/>',
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}" stroke="#888"/>',
        f'<text x="{left - 8}" y="{top + 4}" text-anchor="end" font-size="11">'
        f"{top_value:.0f} ms</text>",
        f'<text x="{left - 8}" y="{top + plot_h}" text-anchor="end" font-size="11">0</text>',
        f'<text x="{left}" y="{height - 12}" font-size="11">{history[0]["date"]}</text>',
        f'<text x="{left + plot_w}" y="{height - 12}" text-anchor="end" font-size="11">'
        f"{history[-1]['date']}</text>",
    ]
    for index, (key, (_f, _m, target, label)) in enumerate(MEASURES.items()):
        colour = COLOURS[index % len(COLOURS)]
        points = [
            (x(i), y(float(night["p95_ms"][key])))
            for i, night in enumerate(history)
            if isinstance(night["p95_ms"].get(key), int | float)
        ]
        if len(points) > 1:
            path = " ".join(f"{px:.1f},{py:.1f}" for px, py in points)
            parts.append(
                f'<polyline points="{path}" fill="none" stroke="{colour}" stroke-width="2"/>'
            )
        for px, py in points[-1:]:
            parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3" fill="{colour}"/>')
        parts.append(
            f'<line x1="{left}" y1="{y(target):.1f}" x2="{left + plot_w}" y2="{y(target):.1f}" '
            f'stroke="{colour}" stroke-dasharray="4 4" stroke-opacity="0.6"/>'
        )
        legend_y = top + 16 * index + 10
        parts.append(
            f'<rect x="{left + plot_w + 16}" y="{legend_y - 8}" width="10" height="10" '
            f'fill="{colour}"/>'
        )
        parts.append(
            f'<text x="{left + plot_w + 32}" y="{legend_y + 1}" font-size="11">'
            f"{label} (&lt; {target:.0f} ms)</text>"
        )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main(argv: list[str]) -> int:
    args = list(argv)
    options: dict[str, str] = {}
    for flag in ("--commit", "--date"):
        if flag in args:
            index = args.index(flag)
            options[flag] = args[index + 1]
            del args[index : index + 2]
    if len(args) != 3:
        print(__doc__)
        return 2
    results, history_path, out = Path(args[0]), Path(args[1]), Path(args[2])
    history = json.loads(history_path.read_text(encoding="utf-8")) if history_path.exists() else []
    date = options.get("--date") or dt.datetime.now(dt.UTC).strftime("%Y-%m-%d")
    history = add_night(history, read_night(results), date, options.get("--commit", ""))
    history_path.parent.mkdir(parents=True, exist_ok=True)
    history_path.write_text(json.dumps(history, indent=1) + "\n", encoding="utf-8")
    out.mkdir(parents=True, exist_ok=True)
    (out / "trend.svg").write_text(trend_svg(history), encoding="utf-8")
    (out / "summary.md").write_text(summary_markdown(history), encoding="utf-8")
    print(f"scale_trend: {len(history)} nights; wrote {out / 'trend.svg'} and summary.md")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
