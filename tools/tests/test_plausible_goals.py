"""Tests for the Plausible goal set-up (Q-04-T09)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))

from plausible_goals import main, requests_for  # noqa: E402

GOALS = Path(__file__).resolve().parents[2] / "infra" / "analytics" / "goals.json"


def test_the_four_goals_of_the_funnel() -> None:
    bodies = requests_for(json.loads(GOALS.read_text()))
    assert [b["event_name"] for b in bodies] == [
        "trial_started",
        "accountant_signup",
        "demo_created",
        "subscription_started",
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
        return 200 if body["event_name"] != "demo_created" else 500

    assert main(["https://stats.example/", str(GOALS)], post=post) == 1
    assert len(calls) == 4 and calls[0][2] == "k"
    assert calls[0][1]["site_id"] == "www.numo9.ca"
