"""Tests for the status-page monitor coverage check (Q-04-T12)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))

from check_status_monitors import main, problems  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
MONITORS = ROOT / "infra" / "status" / "monitors.toml"
ZONE = ROOT / "infra" / "dns" / "zone.toml"


def test_numo9_monitors_cover_the_dns_plan() -> None:
    assert main([str(MONITORS), str(ZONE)]) == 0


def test_gaps_are_named() -> None:
    monitors: list[dict[str, object]] = [
        {"name": "Website", "host": "www", "path": "/en", "expect": 200},
        {"name": "Website", "host": "app", "path": "login", "expect": "200"},
    ]
    found = problems(monitors, ZONE)
    assert "no monitor for api" in found
    assert "monitor name 'Website' used twice" in found
    assert "Website: path must start with /" in found
    assert "Website: expected HTTP status missing" in found
