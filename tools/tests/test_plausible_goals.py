"""Tests for the Plausible goal set-up (Q-04-T09)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))

from plausible_goals import main, prop_requests_for, requests_for  # noqa: E402

GOALS = Path(__file__).resolve().parents[2] / "infra" / "analytics" / "goals.json"


def test_the_four_goals_of_the_funnel() -> None:
    bodies = requests_for(json.loads(GOALS.read_text()))
    assert [b["event_name"] for b in bodies] == [
        "trial_started",
        "accountant_signup",
        "demo_created",
        "subscription_started",
        "cta_click",  # funnel steps
        "signup_step",
    ]
    assert {b["goal_type"] for b in bodies} == {"event"}


def test_dry_run_and_sending(monkeypatch: pytest.MonkeyPatch, capsys: Any) -> None:
    assert main(["https://stats.example", str(GOALS), "--dry-run"]) == 0
    assert "PUT https://stats.example/api/v1/sites/goals" in capsys.readouterr().out
    monkeypatch.delenv("PLAUSIBLE_API_KEY", raising=False)
    assert main(["https://stats.example", str(GOALS)]) == 1
    monkeypatch.setenv("PLAUSIBLE_API_KEY", "k")
    calls: list[tuple[str, dict[str, Any], str]] = []

    def post(url: str, body: dict[str, Any], key: str) -> int:
        calls.append((url, body, key))
        return 200 if body.get("event_name") != "demo_created" else 500

    assert main(["https://stats.example/", str(GOALS)], post=post) == 1
    assert len(calls) == 7 and calls[0][2] == "k"
    assert calls[-1][0] == "https://stats.example/api/v1/sites/custom-props"
    assert calls[-1][1] == {"site_id": "www.numo9.ca", "property": "locale"}
    assert calls[0][1]["site_id"] == "www.numo9.ca"


def test_language_dimension_and_funnels_by_language() -> None:
    """X-03-T15 — the ``locale`` property is registered and every funnel is split by it, with
    steps that are all goals the tool creates (or the built-in page view)."""
    config = json.loads(GOALS.read_text())
    assert prop_requests_for(config) == [{"site_id": "www.numo9.ca", "property": "locale"}]
    assert config["custom_props"][0]["values"] == ["en-CA", "fr-CA"]
    goals = {b["event_name"] for b in requests_for(config)} | {"pageview"}
    assert config["funnels"]
    for funnel in config["funnels"]:
        assert funnel["split_by"] == "locale"
        assert set(funnel["steps"]) <= goals, funnel
