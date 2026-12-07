"""S-05-T13 — static checks of .github/workflows/scale-nightly.yml (needs PyYAML; skipped
without it): nightly schedule, the scale scenarios, the trend step and the history branch."""

from __future__ import annotations

from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")
WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "scale-nightly.yml"


def test_nightly_runs_the_scenarios_and_posts_the_trend() -> None:
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    triggers = workflow.get("on", workflow.get(True))
    assert triggers["schedule"][0]["cron"].split()[2:] == ["*", "*", "*"]  # every night
    assert "workflow_dispatch" in triggers
    steps = workflow["jobs"]["scale"]["steps"]
    runs = "\n".join(step.get("run", "") for step in steps)
    assert "tests/perf/run-scale.sh" in runs
    assert "tools/perf/scale_trend.py" in runs
    assert "GITHUB_STEP_SUMMARY" in runs  # the result is posted on the run page
    assert "git push origin HEAD:perf-history" in runs  # the history survives between nights
    k6 = next(step for step in steps if step.get("id") == "k6")
    assert k6["continue-on-error"] is True  # the trend is recorded even when a target is missed
    assert steps[-1]["if"] == "steps.k6.outcome == 'failure'"
