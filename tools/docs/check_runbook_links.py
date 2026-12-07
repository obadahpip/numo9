#!/usr/bin/env python3
"""Every alert rule links to an existing runbook entry (T-04-T12, S-04-T14).

    python tools/docs/check_runbook_links.py infra/        # scans *.yml / *.yaml under the paths

A Prometheus rule file (``groups: [{rules: [{alert: …}]}]``) is found anywhere under the given
paths. Each alerting rule must carry ``runbook_url`` (in ``annotations`` or ``labels``) pointing at
a documentation page that exists **and** at an anchor that exists on that page. Accepted forms:

- a path relative to ``docs/`` — ``runbook/alert-response.md#queues``;
- any URL whose path contains ``/docs/`` — ``https://github.com/<org>/<repo>/blob/main/docs/
  operations/alerts.md#rb-01``;
- a published-site URL — ``https://<docs host>/runbook/alert-response/#queues`` (resolved to
  ``runbook/alert-response.md`` or ``…/index.md``).

Anchors are the heading slugs MkDocs generates (lower case, punctuation dropped, spaces → ``-``)
and explicit ``{ #id }`` attributes. Exit status 1 lists every rule without a valid link; a
repository without alert rules passes (nothing to check).
"""

from __future__ import annotations

import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
EXPLICIT = re.compile(r"\{\s*#([A-Za-z0-9_-]+)[^}]*\}")
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*$", re.M)


@dataclass(frozen=True)
class Problem:
    file: Path
    alert: str
    message: str

    def __str__(self) -> str:
        return f"{self.file}: {self.alert}: {self.message}"


def slugify(text: str) -> str:
    """MkDocs' default ``toc`` slug of a heading."""
    text = EXPLICIT.sub("", text)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^\w\s-]", "", text).strip().lower()
    return re.sub(r"[-\s]+", "-", text)


def anchors(page: Path) -> set[str]:
    text = page.read_text(encoding="utf-8")
    found = set(EXPLICIT.findall(text))
    for heading in HEADING.findall(text):
        explicit = EXPLICIT.search(heading)
        found.add(explicit.group(1) if explicit else slugify(heading))
    return found


def resolve(url: str, docs: Path = DOCS) -> tuple[Path | None, str]:
    """The docs page and anchor a runbook URL points at (page None when it can't exist)."""
    parsed = urlparse(url)
    path, anchor = parsed.path, parsed.fragment
    if "/docs/" in path:
        path = path.split("/docs/", 1)[1]
    path = path.lstrip("/")
    candidates = (
        [path]
        if path.endswith(".md")
        else [
            path.rstrip("/") + ".md",
            (path.rstrip("/") + "/index.md").lstrip("/"),
        ]
    )
    for candidate in candidates:
        page = docs / candidate
        if candidate and page.is_file():
            return page, anchor
    return None, anchor


def alert_rules(data: object) -> list[dict[str, object]]:
    if not isinstance(data, dict) or not isinstance(data.get("groups"), list):
        return []
    rules: list[dict[str, object]] = []
    for group in data["groups"]:
        if isinstance(group, dict):
            rules += [r for r in group.get("rules") or [] if isinstance(r, dict) and "alert" in r]
    return rules


def check_file(path: Path, docs: Path = DOCS) -> list[Problem]:
    import yaml

    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError:
        return []  # not ours to lint (templates with Go syntax etc.)
    problems: list[Problem] = []
    for rule in alert_rules(data):
        name = str(rule["alert"])
        annotations = rule.get("annotations") or {}
        labels = rule.get("labels") or {}
        url = ""
        for source in (annotations, labels):
            if isinstance(source, dict) and source.get("runbook_url"):
                url = str(source["runbook_url"])
                break
        if not url:
            problems.append(Problem(path, name, "no runbook_url annotation or label"))
            continue
        page, anchor = resolve(url, docs)
        if page is None:
            problems.append(Problem(path, name, f"runbook page not found for {url}"))
        elif anchor and anchor not in anchors(page):
            problems.append(
                Problem(path, name, f"anchor #{anchor} not found in {page.relative_to(docs)}")
            )
    return problems


def find_problems(paths: list[Path], docs: Path = DOCS) -> tuple[int, list[Problem]]:
    files = [
        f
        for p in paths
        for f in ([p] if p.is_file() else sorted([*p.rglob("*.yml"), *p.rglob("*.yaml")]))
    ]
    problems: list[Problem] = []
    rules = 0
    for file in files:
        import yaml

        try:
            rules += len(alert_rules(yaml.safe_load(file.read_text(encoding="utf-8"))))
        except yaml.YAMLError:
            continue
        problems += check_file(file, docs)
    return rules, problems


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    paths = [Path(a) for a in args] or [ROOT / "infra"]
    rules, problems = find_problems(paths)
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)
    if not problems:
        print(f"{rules} alert rule(s): every one links to an existing runbook entry.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
