"""fr-CA report per surface and the release gate (X-01-T14; the command is X-01-T22).

Acceptance (T14): the gate fails when a key lacks French; the report covers backend, frontend,
emails, PDFs, CMS and mobile and is written as an artefact (JSON + Markdown).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools import i18n_report
from tools.i18n_report import SurfaceReport, cms_surface, mobile_surface, template_msgids


def test_report_lists_the_six_surfaces_and_writes_the_artefacts(tmp_path: Path) -> None:
    out_json, out_md = tmp_path / "fr-CA.json", tmp_path / "fr-CA.md"
    assert i18n_report.main(["--json-out", str(out_json), "--md-out", str(out_md)]) == 0
    data = json.loads(out_json.read_text(encoding="utf-8"))
    assert [s["surface"] for s in data["surfaces"]] == [
        "backend",
        "frontend",
        "emails",
        "pdfs",
        "cms",
        "mobile",
    ]
    for surface in data["surfaces"]:
        parts = ("missing", "needs_review", "translated", "approved")
        assert surface["total"] == sum(surface[p] for p in parts)
    assert (
        "| Surface | Total | Missing | Needs review | Translated | Approved |"
        in out_md.read_text(encoding="utf-8")
    )


def test_gate_fails_when_a_key_lacks_french(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    locales = tmp_path / "locales"
    locales.mkdir()
    (locales / "en-CA.json").write_text(
        json.dumps({"home": {"title": "Home", "save": "Save"}}), encoding="utf-8"
    )
    (locales / "fr-CA.json").write_text(json.dumps({"home": {"title": "Accueil"}}), "utf-8")
    monkeypatch.setattr(i18n_report, "MOBILE_DIR", locales)
    assert i18n_report.main(["--surface", "mobile", "--fail-on-missing"]) == 1
    assert "1 key(s) without French" in capsys.readouterr().err
    (locales / "fr-CA.json").write_text(
        json.dumps({"home": {"title": "Accueil", "save": "Enregistrer"}}), "utf-8"
    )
    assert i18n_report.main(["--surface", "mobile", "--fail-on-missing"]) == 0
    # Without --fail-on-missing the report never blocks (feature branches).
    (locales / "fr-CA.json").write_text("{}", "utf-8")
    assert i18n_report.main(["--surface", "mobile"]) == 0


def test_template_msgids_match_makemessages() -> None:
    text = (
        '{% load i18n %}{% translate "Invoice" %} {% trans \'Bill to\' context "x" %}'
        "{% blocktranslate with name=a %}Attention: {{ name }}{% endblocktranslate %}"
        "{% blocktranslate trimmed count n=c %}\n  One line\n  {{ n }} items\n"
        "{% plural %}many{% endblocktranslate %}"
    )
    assert template_msgids(text) == {
        "Invoice",
        "Bill to",
        "Attention: %(name)s",
        "One line %(n)s items",
    }


def test_cms_counts_pages_articles_faq_and_media_alt_text() -> None:
    data = {
        "pages": [
            {"key": "home", "locales": [{"locale": "en-ca"}, {"locale": "fr-ca"}]},
            {"key": "pricing", "locales": [{"locale": "en-ca"}]},
        ],
        "blog": [{"translation_key": "b1", "locale": "en-ca"}],
        "faq": [
            {"translation_key": "f1", "locale": "en-ca"},
            {"translation_key": "f1", "locale": "fr-ca"},
        ],
        "media": [{"id": "m1", "alt_text_fr": ""}, {"id": "m2", "alt_text_fr": "Logo"}],
    }
    report = cms_surface(data, "test")
    assert (report.total, report.missing, report.translated) == (6, 3, 3)
    assert report.examples == ["page:pricing", "blog:b1", "media:m1"]


def test_mobile_not_exported_is_said(tmp_path: Path) -> None:
    report = mobile_surface(tmp_path)
    assert report.total == 0 and "not exported" in report.note


def test_examples_are_capped() -> None:
    report = SurfaceReport("x")
    for n in range(50):
        report.add(f"k{n}", "missing")
    assert report.missing == 50 and len(report.examples) == i18n_report.EXAMPLES
