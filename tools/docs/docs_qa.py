#!/usr/bin/env python3
"""Documentation QA (T-04-T15): Canadian spelling, typos and "no Xero wording".

    python tools/docs/docs_qa.py            # checks the reader-facing docs; exit 1 on findings

Links are checked by ``mkdocs build --strict`` itself: mkdocs.yml sets ``validation`` so that a
broken page link **or a missing anchor** fails the strict build (T-04-T15 link checker).

Checks on the reader-facing pages (guides, user guide, runbook, go-live, training), outside
code blocks, inline code and link targets:

1. **en-CA spelling** — US spellings the project does not use (``color``, ``behavior``,
   ``center``, ``catalog``, ``organization``, ``canceled``, ``labeled``…), each reported with the
   Canadian form. One spelling per word (gap-38).
2. **Typos** — ``codespell`` (when installed; ``pip install -r docs/requirements.txt``) with the
   project's ignore list ``tools/docs/codespell-ignore.txt`` (French words, product terms).
3. **No Xero wording** — the guides and the user guide are Numo9's own text: "Xero" may appear
   only where the reader moves data *from* it (export, import, migration, conversion, system of
   record). Comparisons ("beyond Xero", "unlike Xero"), Xero's screen names and URLs are
   reported.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
READER_DIRS = ("guides", "user-guide", "runbook", "golive", "training")
XERO_DIRS = ("guides", "user-guide", "training")
IGNORE_FILE = Path(__file__).resolve().parent / "codespell-ignore.txt"

#: US spelling → the Canadian spelling the project uses.
CANADIAN: dict[str, str] = {
    "color": "colour",
    "colors": "colours",
    "colored": "coloured",
    "favor": "favour",
    "favorite": "favourite",
    "behavior": "behaviour",
    "behaviors": "behaviours",
    "honor": "honour",
    "labor": "labour",
    "neighbor": "neighbour",
    "center": "centre",
    "centers": "centres",
    "centered": "centred",
    "catalog": "catalogue",
    "catalogs": "catalogues",
    "organization": "organisation",
    "organizations": "organisations",
    "canceled": "cancelled",
    "canceling": "cancelling",
    "labeled": "labelled",
    "labeling": "labelling",
    "modeled": "modelled",
    "modeling": "modelling",
    "traveled": "travelled",
    "traveling": "travelling",
    "defense": "defence",
    "offense": "offence",
    "gray": "grey",
    "enrollment": "enrolment",
    "fulfillment": "fulfilment",
    "checkbook": "chequebook",
    "zip code": "postal code",
    "advisor": "adviser",
}

XERO = re.compile(r"\bxero\b", re.I)
XERO_ALLOWED = re.compile(
    r"export|import|migrat|move|moving|conversion|convert|system of record|from xero|"
    r"coming from|leav|switch",
    re.I,
)
CODE_FENCE = re.compile(r"^\s*(```|~~~)")
INLINE = re.compile(r"`[^`]*`|\]\([^)]*\)|<[^>]+>|https?://\S+")


@dataclass(frozen=True)
class Finding:
    path: Path
    line: int
    kind: str
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.kind}: {self.message}"


def prose_lines(path: Path) -> list[tuple[int, str]]:
    """(line number, text) outside code fences, with inline code and link targets removed."""
    out: list[tuple[int, str]] = []
    fenced = False
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if CODE_FENCE.match(line):
            fenced = not fenced
            continue
        if fenced or line.startswith("    ") and not line.strip().startswith(("-", "*", "|")):
            continue
        out.append((number, INLINE.sub(" ", line)))
    return out


def spelling(path: Path, docs: Path = DOCS) -> list[Finding]:
    findings: list[Finding] = []
    for number, text in prose_lines(path):
        lowered = text.lower()
        for us, ca in CANADIAN.items():
            if re.search(rf"\b{re.escape(us)}\b", lowered):
                findings.append(
                    Finding(path.relative_to(docs), number, "spelling", f"'{us}' → '{ca}' (en-CA)")
                )
    return findings


def xero_wording(path: Path, docs: Path = DOCS) -> list[Finding]:
    findings: list[Finding] = []
    for number, text in prose_lines(path):
        if XERO.search(text) and not XERO_ALLOWED.search(text):
            findings.append(
                Finding(
                    path.relative_to(docs),
                    number,
                    "xero-wording",
                    "Xero mentioned outside a moving-your-data context: write Numo9's own text",
                )
            )
    return findings


def codespell(paths: list[Path]) -> list[Finding]:
    tool = shutil.which("codespell")
    if tool is None or not paths:
        return []
    args = [tool, "--quiet-level", "2"]
    if IGNORE_FILE.exists():
        args += ["--ignore-words", str(IGNORE_FILE)]
    result = subprocess.run(  # noqa: S603 — fixed arguments, our own files
        [*args, *map(str, paths)], capture_output=True, text=True, check=False
    )
    findings: list[Finding] = []
    for line in result.stdout.splitlines():
        match = re.match(r"(.+?):(\d+): (.*)", line)
        if match:
            path = Path(match.group(1))
            shown = path.relative_to(DOCS) if path.is_relative_to(DOCS) else path
            findings.append(Finding(shown, int(match.group(2)), "typo", match.group(3)))
    return findings


def reader_pages(docs: Path = DOCS, dirs: tuple[str, ...] = READER_DIRS) -> list[Path]:
    return sorted(p for d in dirs for p in (docs / d).glob("**/*.md") if (docs / d).is_dir())


def run(docs: Path = DOCS) -> list[Finding]:
    pages = reader_pages(docs)
    findings: list[Finding] = []
    for page in pages:
        findings += spelling(page, docs)
    for page in reader_pages(docs, XERO_DIRS):
        findings += xero_wording(page, docs)
    findings += codespell(pages)
    return findings


def main(argv: list[str] | None = None) -> int:
    findings = run()
    for finding in findings:
        print(f"error: {finding}", file=sys.stderr)
    if not findings:
        print(f"docs QA: {len(reader_pages())} pages, 0 findings.")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
