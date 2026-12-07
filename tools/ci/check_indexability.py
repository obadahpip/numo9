"""check_indexability — is a deployed website indexable as it should be? (Q-04-T04)

    python tools/ci/check_indexability.py https://staging.numo9.ca --expect noindex
    python tools/ci/check_indexability.py https://www.numo9.ca --expect index

``noindex`` (staging, previews) passes when every probed URL either refuses anonymous access
(401 / 403 — basic auth) or tells crawlers not to index: ``robots.txt`` with ``Disallow: /`` for
``*`` and pages with ``X-Robots-Tag`` (or ``<meta name="robots">``) containing ``noindex``.

``index`` (production) passes when ``robots.txt`` does not disallow ``/en`` / ``/fr`` for ``*``,
names a ``Sitemap:``, and the website pages answer 200 without ``noindex``.

Probed: ``/robots.txt``, ``/en``, ``/fr``, ``/en/pricing``. Exit 1 on the first failure class;
the findings are printed either way.
"""

from __future__ import annotations

import argparse
import re
import sys
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass

PAGES = ("/en", "/fr", "/en/pricing")
META_ROBOTS = re.compile(
    r"<meta[^>]+name=[\"']robots[\"'][^>]+content=[\"']([^\"']+)[\"']", re.IGNORECASE
)


@dataclass(frozen=True)
class Answer:
    status: int
    headers: dict[str, str]
    body: str


Fetch = Callable[[str], Answer]


def fetch(url: str) -> Answer:
    if not url.startswith(("https://", "http://")):
        raise ValueError(f"not an http(s) URL: {url}")
    request = urllib.request.Request(  # noqa: S310 (scheme checked above)
        url, headers={"User-Agent": "numo9-indexability-check"}
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310
            body = response.read(400_000).decode("utf-8", "replace")
            return Answer(
                response.status, {k.lower(): v for k, v in response.headers.items()}, body
            )
    except urllib.error.HTTPError as error:
        return Answer(error.code, {k.lower(): v for k, v in error.headers.items()}, "")


def robots_groups(text: str) -> dict[str, list[str]]:
    """User-agent → its Disallow values (the groups of robots.txt, RFC 9309)."""
    groups: dict[str, list[str]] = {}
    agents: list[str] = []
    reading_agents = False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            if not reading_agents:
                agents = []
            agents.append(value.lower())
            groups.setdefault(value.lower(), [])
            reading_agents = True
        else:
            reading_agents = False
            if key == "disallow":
                for agent in agents:
                    groups[agent].append(value)
    return groups


def page_noindex(answer: Answer) -> bool:
    if "noindex" in answer.headers.get("x-robots-tag", "").lower():
        return True
    meta = META_ROBOTS.search(answer.body)
    return bool(meta and "noindex" in meta.group(1).lower())


def check(base: str, expect: str, get: Fetch = fetch) -> list[str]:
    base = base.rstrip("/")
    problems: list[str] = []
    robots = get(f"{base}/robots.txt")
    if expect == "noindex":
        if robots.status not in (401, 403) and "/" not in robots_groups(robots.body).get("*", []):
            problems.append("robots.txt does not disallow / for every crawler")
        for path in PAGES:
            answer = get(f"{base}{path}")
            if answer.status not in (401, 403) and not page_noindex(answer):
                problems.append(f"{path}: answers {answer.status} without noindex")
        return problems
    if robots.status != 200:
        problems.append(f"robots.txt answers {robots.status}")
    disallowed = robots_groups(robots.body).get("*", [])
    for path in ("/", "/en", "/fr"):
        if path in disallowed or f"{path}/" in disallowed:
            problems.append(f"robots.txt disallows {path}")
    if not re.search(r"^sitemap:\s*https://", robots.body, re.IGNORECASE | re.MULTILINE):
        problems.append("robots.txt names no https Sitemap")
    for path in PAGES:
        answer = get(f"{base}{path}")
        if answer.status != 200:
            problems.append(f"{path}: answers {answer.status}")
        elif page_noindex(answer):
            problems.append(f"{path}: says noindex")
    return problems


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("url")
    parser.add_argument("--expect", choices=("index", "noindex"), required=True)
    args = parser.parse_args(argv)
    problems = check(args.url, args.expect)
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)
    print(f"check_indexability: {args.url} expected {args.expect}, {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
