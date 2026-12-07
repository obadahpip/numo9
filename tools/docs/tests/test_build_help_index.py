"""Tests for the in-app Help index generator (T-04-T14)."""

from __future__ import annotations

from pathlib import Path

from build_help_index import main, plain, render, sections


def test_sections_have_anchor_urls_and_plain_excerpts(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    (docs / "guides").mkdir(parents=True)
    page = docs / "guides" / "admin.md"
    page.write_text(
        "# Admin guide\n\nIntro **text** with a [link](x.md).\n\n"
        "## Lock dates { #lock-dates }\n\nHow do I `lock`?\n\n```bash\n# not a heading\n```\n"
        "### Moving back\n\nNeeds a reason.\n",
        encoding="utf-8",
    )
    found = sections(page, docs)
    assert [s["url"] for s in found] == [
        "guides/admin/",
        "guides/admin/#lock-dates",
        "guides/admin/#moving-back",
    ]
    assert found[0] == {
        "page": "Admin guide",
        "section": "",
        "url": "guides/admin/",
        "text": "Intro text with a link.",
    }
    assert found[1]["section"] == "Lock dates" and found[1]["text"] == "How do I lock ?"
    assert found[2]["page"] == "Admin guide"


def test_plain_and_excerpt() -> None:
    assert plain('!!! warning "Careful"\n    Don\'t | do `x`') == "Don't do x"


def test_committed_index_is_current() -> None:
    assert main(["--check"]) == 0
    assert '"url":"guides/organisation-admin/#lock-dates"' in render()
