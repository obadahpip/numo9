"""Tests for the documentation QA checks (T-04-T15)."""

from __future__ import annotations

from pathlib import Path

import docs_qa
import pytest


def page(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / "docs" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_us_spellings_are_reported_outside_code(tmp_path: Path) -> None:
    path = page(
        tmp_path,
        "guides/a.md",
        "The color of the Organization.\n\n```css\ncolor: red\n```\nUse `center` here.\n"
        "See [x](color.md) and the colour and cancelled cheque.\n",
    )
    found = docs_qa.spelling(path, tmp_path / "docs")
    assert [(f.line, f.message) for f in found] == [
        (1, "'color' → 'colour' (en-CA)"),
        (1, "'organization' → 'organisation' (en-CA)"),
    ]


def test_xero_only_in_a_moving_your_data_context(tmp_path: Path) -> None:
    path = page(
        tmp_path,
        "user-guide/b.md",
        "Export your contacts from Xero first.\nUnlike Xero, Numo9 keeps the number.\n"
        "Coming from Xero? Start here.\n",
    )
    found = docs_qa.xero_wording(path, tmp_path / "docs")
    assert [f.line for f in found] == [2]


def test_codespell_findings_are_parsed(tmp_path: Path) -> None:
    pytest.importorskip("codespell_lib")
    path = page(tmp_path, "guides/c.md", "This is teh guide.\n")
    found = docs_qa.codespell([path])
    assert [(f.line, f.kind) for f in found] == [(1, "typo")]
    assert "teh" in found[0].message


def test_repository_docs_pass() -> None:
    assert docs_qa.main([]) == 0


def test_strict_build_validates_anchors() -> None:
    text = (docs_qa.ROOT / "mkdocs.yml").read_text(encoding="utf-8")
    assert "validation:" in text and "  anchors: warn" in text
