"""S-05-T13 — tools/perf/scale_trend.py: nightly k6 summaries → history, SVG trend, summary."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "perf"))

import scale_trend  # noqa: E402


def summaries(tmp_path: Path, report: float, directory: float) -> Path:
    results = tmp_path / f"results-{report}"
    results.mkdir()
    files = {
        "scale-reports": {"http_req_duration{endpoint:report}": {"avg": 900, "p(95)": report}},
        "scale-directory": {"http_req_duration{endpoint:directory}": {"p(95)": directory}},
        "scale-dashboard": {
            "http_req_duration{endpoint:practice-dashboard}": {"p(95)": 800.25},
            "page_load": {"p(95)": 1200},
        },
        # concurrency missing: a scenario that didn't produce a summary
    }
    for name, metrics in files.items():
        (results / f"{name}.json").write_text(json.dumps({"metrics": metrics}), encoding="utf-8")
    return results


def test_nights_accumulate_and_the_trend_is_drawn(tmp_path: Path) -> None:
    history = tmp_path / "history" / "scale.json"
    out = tmp_path / "out"
    first = summaries(tmp_path, 2500, 250)
    second = summaries(tmp_path, 3200, 240)

    assert scale_trend.main([str(first), str(history), str(out), "--date", "2027-03-01"]) == 0
    assert (
        scale_trend.main(
            [
                str(second),
                str(history),
                str(out),
                "--date",
                "2027-03-02",
                "--commit",
                "abc123def456",
            ]
        )
        == 0
    )

    nights = json.loads(history.read_text(encoding="utf-8"))
    assert [n["date"] for n in nights] == ["2027-03-01", "2027-03-02"]
    assert nights[1]["p95_ms"]["report_p95"] == 3200.0
    assert nights[1]["p95_ms"]["practice_dashboard_p95"] == 800.2
    assert nights[1]["p95_ms"]["concurrent_report_p95"] is None
    summary = (out / "summary.md").read_text(encoding="utf-8")
    assert "Nightly scale run — 2027-03-02 (abc123de)" in summary
    assert "| Reports p95 | 3200 ms | < 3000 ms | ❌ missed | +700 ms |" in summary
    assert "| Directory p95 | 240 ms | < 300 ms | ✅ met | -10 ms |" in summary
    assert "| Reports p95, 50 users/org | — | < 3000 ms | no data | — |" in summary
    svg = (out / "trend.svg").read_text(encoding="utf-8")
    assert svg.startswith('<svg xmlns="http://www.w3.org/2000/svg"') and svg.rstrip().endswith(
        "</svg>"
    )
    assert svg.count("<polyline ") == 4  # four measures with two nights of data
    assert svg.count('stroke-dasharray="4 4"') == len(scale_trend.MEASURES)  # target lines
    assert svg.count("<text") >= 4 + len(scale_trend.MEASURES)  # axes + legend


def test_history_is_capped(tmp_path: Path) -> None:
    night: dict[str, float | None] = dict.fromkeys(scale_trend.MEASURES, 1.0)
    history: list[dict[str, object]] = []
    for day in range(scale_trend.KEEP + 10):
        history = scale_trend.add_night(history, night, f"d{day}", "")
    assert len(history) == scale_trend.KEEP
    assert history[0]["date"] == "d10"


def test_usage_error_without_arguments(capsys: object) -> None:
    assert scale_trend.main([]) == 2
