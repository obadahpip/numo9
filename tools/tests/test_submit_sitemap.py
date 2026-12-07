"""Tests for the production sitemap submission (Q-04-T10)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))

from submit_sitemap import Call, bing_call, google_call, main  # noqa: E402

SITE = "https://www.numo9.ca"
SITEMAP = "<urlset><url><loc>https://www.numo9.ca/en</loc></url></urlset>"


def fake(answers: dict[str, int]) -> tuple[list[Call], object]:
    calls: list[Call] = []

    def transport(call: Call) -> tuple[int, str]:
        calls.append(call)
        if call.method == "GET":
            return answers.get("sitemap", 200), SITEMAP
        return answers.get("google" if "googleapis" in call.url else "bing", 200), ""

    return calls, transport


def test_staging_is_never_submitted() -> None:
    calls, transport = fake({})
    assert main([SITE, "--env", "staging"], transport=transport) == 0  # type: ignore[arg-type]
    assert calls == []


def test_calls_for_both_engines() -> None:
    google = google_call(SITE, f"{SITE}/sitemap.xml", "tok")
    assert google.method == "PUT"
    assert google.url == (
        "https://www.googleapis.com/webmasters/v3/sites/sc-domain%3Anumo9.ca/sitemaps/"
        "https%3A%2F%2Fwww.numo9.ca%2Fsitemap.xml"
    )
    assert google.headers == {"Authorization": "Bearer tok"}
    bing = bing_call(SITE, f"{SITE}/sitemap.xml", "k&y")
    assert bing.url.endswith("SubmitFeed?apikey=k%26y")
    assert json.loads(bing.body or b"{}") == {
        "siteUrl": SITE,
        "feedUrl": f"{SITE}/sitemap.xml",
    }


def test_production_submits_where_credentials_exist(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_SEARCH_CONSOLE_TOKEN", "tok")
    monkeypatch.delenv("BING_WEBMASTER_API_KEY", raising=False)
    calls, transport = fake({})
    assert main([SITE, "--env", "production"], transport=transport) == 0  # type: ignore[arg-type]
    # both language sitemaps (X-03-T04) are checked, then submitted
    assert [c.method for c in calls] == ["GET", "GET", "PUT", "PUT"]
    assert [c.url for c in calls[:2]] == [
        f"{SITE}/sitemaps/en-ca.xml",
        f"{SITE}/sitemaps/fr-ca.xml",
    ]
    assert calls[3].url.endswith("%2Fsitemaps%2Ffr-ca.xml")
    monkeypatch.setenv("BING_WEBMASTER_API_KEY", "key")
    calls, transport = fake({"bing": 400})
    assert main([SITE, "--env", "production"], transport=transport) == 1  # type: ignore[arg-type]


def test_a_broken_sitemap_is_not_submitted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_SEARCH_CONSOLE_TOKEN", "tok")
    calls, transport = fake({"sitemap": 500})
    assert main([SITE, "--env", "production"], transport=transport) == 1  # type: ignore[arg-type]
    assert [c.method for c in calls] == ["GET"]
