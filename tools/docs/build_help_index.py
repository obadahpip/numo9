#!/usr/bin/env python3
"""Search index of the guides for the in-app Help panel (T-04-T14).

    python tools/docs/build_help_index.py           # (re)write frontend/src/help/guides-index.json
    python tools/docs/build_help_index.py --check   # CI: fail when the index is out of date

One entry per section (``#``, ``##``, ``###`` heading) of the task guides (``docs/guides/``) and
the user guide (``docs/user-guide/``): the page title, the section heading, its anchor (the slug
MkDocs gives it, or its ``{ #id }``), the site-relative URL and the first words of its text in
plain text. The Help panel searches it in the browser (no server, no network) and opens the
section on the documentation site. Deterministic output, so ``--check`` can compare bytes.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_runbook_links import EXPLICIT, slugify  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
OUTPUT = ROOT / "frontend" / "src" / "help" / "guides-index.json"
SOURCES = ("guides", "user-guide")
EXCERPT = 180
HEADING = re.compile(r"^(#{1,3})\s+(.*?)\s*$")


def plain(markdown: str) -> str:
    text = re.sub(r"```.*?```", " ", markdown, flags=re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"!!!\s+\w+(\s+\"[^\"]*\")?", " ", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[`*_|>#]", " ", text)
    text = re.sub(r"-{3,}", " ", text)
    return " ".join(text.split())


def _excerpt(text: str) -> str:
    if len(text) <= EXCERPT:
        return text
    cut = text[:EXCERPT].rsplit(" ", 1)[0]
    return cut + "…"


def page_url(relative: str) -> str:
    stem = relative[: -len(".md")]
    return stem[: -len("index")] if stem.endswith("index") else stem + "/"


def sections(path: Path, docs: Path = DOCS) -> list[dict[str, str]]:
    relative = path.relative_to(docs).as_posix()
    url = page_url(relative)
    lines = path.read_text(encoding="utf-8").splitlines()
    out: list[dict[str, str]] = []
    page_title = ""
    current: dict[str, str] | None = None
    body: list[str] = []
    in_code = False

    def close() -> None:
        if current is not None:
            current["text"] = _excerpt(plain("\n".join(body)))
            out.append(current)

    for line in lines:
        if line.lstrip().startswith("```"):
            in_code = not in_code
        match = None if in_code else HEADING.match(line)
        if match:
            close()
            body = []
            raw = match.group(2)
            explicit = EXPLICIT.search(raw)
            heading = plain(EXPLICIT.sub("", raw))
            level = len(match.group(1))
            if level == 1:
                page_title = heading
                anchor = ""
            else:
                anchor = explicit.group(1) if explicit else slugify(raw)
            current = {
                "page": page_title or heading,
                "section": "" if level == 1 else heading,
                "url": url + (f"#{anchor}" if anchor else ""),
                "text": "",
            }
        else:
            body.append(line)
    close()
    return out


def build(docs: Path = DOCS) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    for source in SOURCES:
        for path in sorted((docs / source).glob("*.md")):
            entries += sections(path, docs)
    return entries


def render(docs: Path = DOCS) -> str:
    return json.dumps(build(docs), ensure_ascii=False, separators=(",", ":")) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    text = render()
    if "--check" in args:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if current != text:
            print(
                f"error: {OUTPUT.relative_to(ROOT)} is out of date: run "
                "`python tools/docs/build_help_index.py`",
                file=sys.stderr,
            )
            return 1
        print(f"Help index up to date ({len(json.loads(text))} sections).")
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(text, encoding="utf-8")
    print(f"{len(json.loads(text))} sections written to {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
