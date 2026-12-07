"""Tests for the hreflang / canonical checker (Q-04-T06)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))

from check_hreflang import check_page, parse_links, sitemap_paths  # noqa: E402

ORIGIN = "https://www.numo9.ca"


def head(canonical: str, links: dict[str, str]) -> str:
    tags = "".join(f'<link rel="alternate" hreflang="{c}" href="{h}"/>' for c, h in links.items())
    return f'<html><head><link rel="canonical" href="{canonical}"/>{tags}</head></html>'


def good_site(path_en: str, path_fr: str) -> dict[str, str]:
    links = {
        "en-CA": ORIGIN + path_en,
        "fr-CA": ORIGIN + path_fr,
        "x-default": ORIGIN + path_en,
    }
    return {path_en: head(ORIGIN + path_en, links), path_fr: head(ORIGIN + path_fr, links)}


def server(pages: dict[str, str]):  # noqa: ANN201
    def get(url: str) -> tuple[int, str]:
        path = url.removeprefix("http://127.0.0.1:3101").removeprefix(ORIGIN)
        return (200, pages[path]) if path in pages else (404, "")

    return get


def test_parser() -> None:
    links, duplicates = parse_links(
        '<link rel="canonical" href="/a"><link rel="alternate" hreflang="fr-CA" href="b">'
        '<link rel="alternate" hreflang="fr-CA" href="c"><link rel="alternate" href="feed">'
    )
    assert links.canonical == "/a" and links.alternates == {"fr-CA": "c"}
    assert duplicates == ["fr-CA"]


def test_reciprocal_pages_pass_also_on_a_local_server() -> None:
    pages = good_site("/en/pricing", "/fr/pricing")
    assert check_page("/fr/pricing", ORIGIN, ORIGIN, server(pages)) == []
    local = "http://127.0.0.1:3101"
    assert check_page("/en/pricing", local, ORIGIN, server(pages)) == []


def test_missing_return_link_and_self_reference() -> None:
    pages = good_site("/en/pricing", "/fr/pricing")
    pages["/fr/pricing"] = head(
        ORIGIN + "/fr/pricing",
        {
            "en-CA": ORIGIN + "/en/about",
            "fr-CA": ORIGIN + "/fr/pricing",
            "x-default": ORIGIN + "/en/about",
        },
    )
    found = check_page("/en/pricing", ORIGIN, ORIGIN, server(pages))
    assert any("does not link back" in p for p in found)
    found = check_page("/fr/pricing", ORIGIN, ORIGIN, server(pages))
    assert any("answers 404" in p for p in found)


def test_codes_canonical_absolute_and_x_default() -> None:
    pages = {
        "/en": head(
            "/en",
            {"en": ORIGIN + "/en", "fr-CA": "/fr", "x-default": ORIGIN + "/fr"},
        )
    }
    found = check_page("/en", ORIGIN, ORIGIN, server(pages))
    assert any("canonical '/en'" in p for p in found)
    assert any("hreflang codes" in p for p in found)
    assert any("is not absolute" in p for p in found)
    assert any("does not list itself under en-CA" in p for p in found)
    assert any("x-default must be the English page" in p for p in found)


def test_sitemap_paths() -> None:
    xml = f"<urlset><url><loc>{ORIGIN}/en</loc></url><url><loc>{ORIGIN}/fr/x</loc></url></urlset>"
    assert sitemap_paths(ORIGIN, ORIGIN, lambda url: (200, xml)) == ["/en", "/fr/x"]
