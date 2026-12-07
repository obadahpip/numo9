"""``manage.py i18n_report`` (X-01-T22): six surfaces with counts, JSON and Markdown, CMS from the
database."""

from __future__ import annotations

import json
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import CommandError, call_command

from numo9.website_cms.models import Page, PageLocale, PageRevision

pytestmark = pytest.mark.django_db


def run(*args: str) -> str:
    out = StringIO()
    call_command("i18n_report", *args, stdout=out)
    return out.getvalue()


def test_json_lists_six_surfaces_with_counts() -> None:
    data = json.loads(run("--format", "json"))
    surfaces = {s["surface"]: s for s in data["surfaces"]}
    assert list(surfaces) == ["backend", "frontend", "emails", "pdfs", "cms", "mobile"]
    for s in surfaces.values():
        assert {"total", "missing", "needs_review", "translated", "approved"} <= set(s)
        assert s["total"] == s["missing"] + s["needs_review"] + s["translated"] + s["approved"]
    assert surfaces["frontend"]["total"] > 1000 and surfaces["backend"]["total"] > 1000
    assert surfaces["cms"]["note"] == "source: database"


def test_markdown_and_files(tmp_path: Path) -> None:
    md, js = tmp_path / "r.md", tmp_path / "r.json"
    text = run("--md-out", str(md), "--json-out", str(js), "--surface", "emails")
    assert "| emails |" in text and md.read_text(encoding="utf-8") == text
    assert json.loads(js.read_text(encoding="utf-8"))["surfaces"][0]["surface"] == "emails"


def locale(page: Page, code: str, slug: str, title: str) -> None:
    row = PageLocale.objects.create(page=page, locale=code, slug=slug)
    row.latest_revision = PageRevision.objects.create(page_locale=row, number=1, title=title)
    row.save(update_fields=["latest_revision"])


def test_cms_counts_come_from_the_database() -> None:
    before = json.loads(run("--format", "json", "--surface", "cms"))["surfaces"][0]
    page = Page.objects.create(key="x01-test-page", kind="standard")
    locale(page, "en-ca", "x01-test-page", "Test page")
    after = json.loads(run("--format", "json", "--surface", "cms"))["surfaces"][0]
    assert after["total"] == before["total"] + 1
    assert after["missing"] == before["missing"] + 1  # English only
    locale(page, "fr-ca", "x01-page-essai", "Page d’essai")
    final = json.loads(run("--format", "json", "--surface", "cms"))["surfaces"][0]
    assert final["missing"] == before["missing"]


def test_fail_on_missing() -> None:
    with pytest.raises(CommandError, match="without French"):
        run("--surface", "frontend", "--fail-on-missing")
