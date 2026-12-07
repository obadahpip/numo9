"""Tests for the deployed-site indexability check (Q-04-T04)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))

from check_indexability import Answer, check, page_noindex, robots_groups  # noqa: E402

STAGING_ROBOTS = "User-Agent: *\nDisallow: /\n"
PROD_ROBOTS = (
    "User-Agent: *\nAllow: /\nDisallow: /o/\nDisallow: /api/\n\n"
    "Sitemap: https://www.numo9.ca/sitemap.xml\n"
)


def site(robots: str, page: Answer) -> object:
    def get(url: str) -> Answer:
        return Answer(200, {}, robots) if url.endswith("/robots.txt") else page

    return get


def test_robots_groups() -> None:
    groups = robots_groups("User-agent: a\nUser-agent: B\nDisallow: /x\n\nUser-agent: *\nDisallow:")
    assert groups == {"a": ["/x"], "b": ["/x"], "*": [""]}


def test_staging_passes_with_disallow_and_noindex_header() -> None:
    page = Answer(200, {"x-robots-tag": "noindex, nofollow"}, "<html>")
    assert check("https://staging.example", "noindex", site(STAGING_ROBOTS, page)) == []


def test_staging_behind_basic_auth_passes() -> None:
    assert check("https://s.example", "noindex", lambda url: Answer(401, {}, "")) == []


def test_indexable_staging_fails() -> None:
    found = check("https://s.example", "noindex", site(PROD_ROBOTS, Answer(200, {}, "<html>")))
    assert "robots.txt does not disallow / for every crawler" in found
    assert "/en: answers 200 without noindex" in found


def test_production_passes_and_catches_a_stray_noindex() -> None:
    good = Answer(200, {}, '<meta name="robots" content="index, follow">')
    assert check("https://www.numo9.ca", "index", site(PROD_ROBOTS, good)) == []
    bad = Answer(200, {}, '<meta name="robots" content="noindex">')
    assert page_noindex(bad)
    found = check("https://www.numo9.ca", "index", site(STAGING_ROBOTS, bad))
    assert "robots.txt disallows /" in found
    assert "robots.txt names no https Sitemap" in found
    assert "/en: says noindex" in found
