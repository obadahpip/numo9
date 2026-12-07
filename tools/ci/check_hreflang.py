"""check_hreflang — hreflang and canonical tags of a running website (Q-04-T06, X-03-T03).

    python tools/ci/check_hreflang.py http://127.0.0.1:3101 [--paths /en /fr/tarifs …]
    python tools/ci/check_hreflang.py https://www.numo9.ca --sitemap

Fetches each page (by default the website's main pages in both languages; ``--sitemap`` reads
every ``<loc>`` of ``/sitemap.xml``) and checks, like the usual hreflang validators:

- a ``<link rel="canonical">`` that is absolute and points at the page itself (query dropped);
- ``<link rel="alternate" hreflang>`` among ``en-CA``, ``fr-CA`` and ``x-default`` — always its
  own language and ``x-default``, the other language when the page is published in it (a legal
  page or article in one language lists only itself, X-03-T03) — absolute URLs, one URL per code;
- the page lists itself (self-reference) under its own language;
- **return links**: every alternate page answers 200 and lists the same set back;
- ``x-default`` is the English page (the only language's page when there is no English one).

French pages use localised slugs (``/fr/tarifs``, X-03-T02); a check of ``/fr/pricing`` fails on
the canonical, as the address redirects.

``--origin`` (default: the base URL) is the canonical origin the absolute URLs must use; pass
the production origin when checking a local server started with ``NUMO9_SITE_URL`` set to it.
Exit 1 on any problem.
"""

from __future__ import annotations

import argparse
import re
import sys
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urlsplit

DEFAULT_PATHS = (
    "/en",
    "/fr",
    "/en/pricing",
    "/fr/tarifs",
    "/en/products",
    "/en/products/payroll",
    "/fr/produits/taxes",
    "/en/accountants",
    "/en/demo",
    "/en/resources",
    "/en/about",
    "/fr/contact",
    "/en/legal/privacy",
)
EXPECTED = {"en-CA", "fr-CA", "x-default"}
LANG_OF_SEGMENT = {"en": "en-CA", "fr": "fr-CA"}


@dataclass
class Links:
    canonical: str | None
    alternates: dict[str, str]


class _LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.canonical: str | None = None
        self.alternates: dict[str, str] = {}
        self.duplicates: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "link":
            return
        values = {k.lower(): (v or "") for k, v in attrs}
        rel = values.get("rel", "").lower().split()
        if "canonical" in rel:
            self.canonical = values.get("href")
        elif "alternate" in rel and "hreflang" in values:
            code = values["hreflang"]
            if code in self.alternates:
                self.duplicates.append(code)
            self.alternates[code] = values.get("href", "")


def parse_links(html: str) -> tuple[Links, list[str]]:
    parser = _LinkParser()
    parser.feed(html)
    return Links(parser.canonical, parser.alternates), parser.duplicates


Fetch = Callable[[str], tuple[int, str]]


def fetch(url: str) -> tuple[int, str]:
    if not url.startswith(("https://", "http://")):
        raise ValueError(f"not an http(s) URL: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": "numo9-hreflang-check"})  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
            return response.status, response.read(2_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, ""


def _swap_origin(url: str, origin: str, base: str) -> str:
    """The URL to fetch for a canonical-origin URL when checking another server."""
    return base + url[len(origin) :] if url.startswith(origin) else url


def check_page(path: str, base: str, origin: str, get: Fetch) -> list[str]:
    status, html = get(base + path)
    if status != 200:
        return [f"{path}: answers {status}"]
    links, duplicates = parse_links(html)
    problems = [f"{path}: hreflang {code} given twice" for code in duplicates]
    own = origin + path.split("?", 1)[0]
    if links.canonical != own:
        problems.append(f"{path}: canonical {links.canonical!r}, expected {own!r}")
    codes = set(links.alternates)
    segment = path.strip("/").split("/", 1)[0]
    lang = LANG_OF_SEGMENT.get(segment)
    required = {"x-default", *([lang] if lang else [])}
    if not required <= codes or not codes <= EXPECTED:
        problems.append(f"{path}: hreflang codes {sorted(codes)}, expected {sorted(EXPECTED)}")
    for code, href in links.alternates.items():
        if urlsplit(href).scheme not in ("http", "https") or not href.startswith(origin):
            problems.append(f"{path}: hreflang {code} → {href!r} is not absolute on {origin}")
    if lang and links.alternates.get(lang) != own:
        problems.append(f"{path}: does not list itself under {lang}")
    default = links.alternates.get("en-CA") or links.alternates.get("fr-CA")
    if links.alternates.get("x-default") != default:
        problems.append(f"{path}: x-default must be the English page")
    for code, href in links.alternates.items():
        if code == "x-default" or href == own:
            continue
        other_status, other_html = get(_swap_origin(href, origin, base))
        if other_status != 200:
            problems.append(f"{path}: alternate {code} {href} answers {other_status}")
            continue
        back, _ = parse_links(other_html)
        if back.alternates != links.alternates:
            problems.append(f"{path}: {href} does not link back with the same hreflang set")
    return problems


def sitemap_paths(base: str, origin: str, get: Fetch) -> list[str]:
    status, xml = get(f"{base}/sitemap.xml")
    if status != 200:
        return []
    return [loc[len(origin) :] or "/" for loc in re.findall(r"<loc>([^<]+)</loc>", xml)]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("base")
    parser.add_argument("--origin", help="canonical origin of absolute URLs (default: base)")
    parser.add_argument("--paths", nargs="*", default=list(DEFAULT_PATHS))
    parser.add_argument("--sitemap", action="store_true", help="check every URL of the sitemap")
    args = parser.parse_args(argv)
    base = args.base.rstrip("/")
    origin = (args.origin or base).rstrip("/")
    paths = sitemap_paths(base, origin, fetch) if args.sitemap else args.paths
    problems: list[str] = []
    for path in paths:
        problems += check_page(path, base, origin, fetch)
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)
    print(f"check_hreflang: {len(paths)} page(s), {len(problems)} problem(s)")
    return 1 if problems or not paths else 0


if __name__ == "__main__":
    sys.exit(main())
