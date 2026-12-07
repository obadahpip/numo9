"""Tests for the Weblate deployment checks and bootstrap (X-01-T02)."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "i18n"))

import tms_bootstrap  # type: ignore[import-not-found]  # noqa: E402
import tms_check  # type: ignore[import-not-found]  # noqa: E402

from numo9.i18n.tms import COMPONENTS, component_payload  # noqa: E402


def test_committed_tms_stack_passes_the_static_checks() -> None:
    assert tms_check.check() == []


def test_literal_secret_unpinned_image_and_open_registration_are_rejected(tmp_path: Path) -> None:
    text = tms_check.COMPOSE.read_text(encoding="utf-8")
    text = text.replace("${WEBLATE_ADMIN_PASSWORD:?set in .env}", "hunter2")
    text = text.replace('WEBLATE_REGISTRATION_OPEN: "0"', 'WEBLATE_REGISTRATION_OPEN: "1"')
    text = text.replace("image: redis:7.4.12-alpine", "image: redis:latest")
    bad = tmp_path / "compose.yml"
    bad.write_text(text, encoding="utf-8")
    errors = tms_check.check(bad)
    assert "weblate: WEBLATE_ADMIN_PASSWORD has a literal value — put it in .env" in errors
    assert "weblate: WEBLATE_REGISTRATION_OPEN must be '0'" in errors
    assert "cache: image 'redis:latest' must be pinned (or set from .env)" in errors


def test_template_must_list_every_variable(tmp_path: Path) -> None:
    template = tmp_path / "tms.env.template"
    template.write_text("TMS_DOMAIN=x\n", encoding="utf-8")
    errors = tms_check.check(template_path=template)
    assert any("WEBLATE_GITHUB_TOKEN" in e and e.startswith("tms.env.template") for e in errors)


@pytest.mark.skipif(shutil.which("docker") is None, reason="docker not installed")
def test_docker_compose_accepts_the_file() -> None:
    assert tms_check.compose_config() == []


def test_components_pull_from_git_and_push_pull_requests_with_the_bot() -> None:
    frontend, backend = (
        component_payload(c, repo="https://github.com/o/numo9.git", branch="main", push="P")
        for c in COMPONENTS
    )
    assert frontend["file_format"] == "json-nested"
    assert frontend["template"] == "frontend/messages/en-CA.json"
    assert "icu-message-format" in frontend["check_flags"]
    assert backend["file_format"] == "po"
    assert backend["filemask"] == "backend/locale/*/LC_MESSAGES/django.po"
    for payload in (frontend, backend):
        assert payload["vcs"] == "github" and payload["branch"] == "main"
        assert payload["push_branch"].startswith("weblate/")
        assert payload["manage_units"] is False  # keys are added in Git only


def test_bootstrap_dry_run_sends_nothing(capsys: pytest.CaptureFixture[str]) -> None:
    assert tms_bootstrap.main(["--repo", "https://github.com/o/numo9.git", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "POST /api/projects/numo9/components/" in out and '"slug": "backend"' in out
