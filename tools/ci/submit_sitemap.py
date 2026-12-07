"""submit_sitemap — submit the production sitemaps to Google Search Console and Bing (Q-04-T10).

Since X-03-T04 the website has one sitemap per language — ``/sitemaps/en-ca.xml`` and
``/sitemaps/fr-ca.xml`` (the ones robots.txt names) — and both are submitted.

    python tools/ci/submit_sitemap.py https://www.numo9.ca --env production [--dry-run]

Production only: any other ``--env`` exits without sending (staging is never submitted, nor
verified). For each engine whose credentials are set:

- **Google** — Search Console API ``PUT https://www.googleapis.com/webmasters/v3/sites/
  {site}/sitemaps/{feed}`` with ``GOOGLE_SEARCH_CONSOLE_TOKEN`` (an OAuth access token of a
  service account added as an owner of the verified property; the property is the *Domain*
  property ``sc-domain:<domain>``, verified by the DNS TXT record of the plan);
- **Bing** — Webmaster API ``POST https://ssl.bing.com/webmaster/api.svc/json/SubmitFeed`` with
  ``BING_WEBMASTER_API_KEY`` (site verified by the plan's CNAME).

An engine without credentials is skipped with a note. Before sending, every sitemap must answer
200 and contain at least one ``<loc>`` (none is sent otherwise). Exit 1 when a submission fails.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass

#: The sitemap of each language (X-03-T04), as robots.txt names them.
SITEMAPS = ("/sitemaps/en-ca.xml", "/sitemaps/fr-ca.xml")


@dataclass(frozen=True)
class Call:
    method: str
    url: str
    body: bytes | None
    headers: dict[str, str]


Send = Callable[[Call], tuple[int, str]]


def send(call: Call) -> tuple[int, str]:
    if not call.url.startswith("https://"):
        raise ValueError("https only")
    request = urllib.request.Request(  # noqa: S310 (https checked)
        call.url, data=call.body, method=call.method, headers=call.headers
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
            return int(response.status), response.read(200_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return int(error.code), ""


def google_call(site: str, sitemap: str, token: str) -> Call:
    domain = urllib.parse.urlsplit(site).hostname or ""
    if domain.startswith("www."):
        domain = domain[4:]
    prop = urllib.parse.quote(f"sc-domain:{domain}", safe="")
    feed = urllib.parse.quote(sitemap, safe="")
    return Call(
        "PUT",
        f"https://www.googleapis.com/webmasters/v3/sites/{prop}/sitemaps/{feed}",
        None,
        {"Authorization": f"Bearer {token}"},
    )


def bing_call(site: str, sitemap: str, key: str) -> Call:
    return Call(
        "POST",
        "https://ssl.bing.com/webmaster/api.svc/json/SubmitFeed?apikey="
        + urllib.parse.quote(key, safe=""),
        json.dumps({"siteUrl": site, "feedUrl": sitemap}).encode(),
        {"Content-Type": "application/json; charset=utf-8"},
    )


def main(argv: Sequence[str] | None = None, transport: Send = send) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("site", help="https://www.<domain>")
    parser.add_argument("--env", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if args.env != "production":
        print(f"submit_sitemap: {args.env} is not production; nothing submitted")
        return 0
    site = args.site.rstrip("/")
    sitemaps = [f"{site}{path}" for path in SITEMAPS]
    for sitemap in sitemaps:
        status, body = transport(Call("GET", sitemap, None, {"User-Agent": "numo9-sitemap-submit"}))
        if status != 200 or "<loc>" not in body:
            print(f"error: {sitemap} answers {status} without <loc> entries", file=sys.stderr)
            return 1
    calls: list[tuple[str, Call]] = []
    token = os.environ.get("GOOGLE_SEARCH_CONSOLE_TOKEN", "")
    key = os.environ.get("BING_WEBMASTER_API_KEY", "")
    if token:
        calls += [("google", google_call(site, sitemap, token)) for sitemap in sitemaps]
    else:
        print("note: GOOGLE_SEARCH_CONSOLE_TOKEN not set; Google skipped")
    if key:
        calls += [("bing", bing_call(site, sitemap, key)) for sitemap in sitemaps]
    else:
        print("note: BING_WEBMASTER_API_KEY not set; Bing skipped")
    failed = 0
    for engine, call in calls:
        if args.dry_run:
            print(f"{engine}: {call.method} {call.url.split('apikey=')[0]}")
            continue
        status, _ = transport(call)
        ok = 200 <= status < 300
        failed += not ok
        print(f"{engine}: {'submitted' if ok else 'FAILED'} ({status})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
