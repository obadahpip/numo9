"""Read the UAT test scripts in ``docs/uat/`` (T-02-T02; scripts written in T-02-T07…T27).

A script page holds, per deliverable, a ``## <ID> · <title>`` section with one table; each table
row is one sheet row::

    | Ref | Criterion | Steps | Test data | Expected result | Gap |
    |---|---|---|---|---|---|
    | D-03b-AC1 | editing invoice 101 … | 1. Open `/sales/invoices` …<br>2. … | … | … | gap-07 |

- ``Ref`` — the row's key: a Plan criterion (``D-03b-AC1``, ``gap-27``) or, for a deliverable
  whose Plan card says "as v1.0", a criterion the script itself defines from the phase plan;
- ``Criterion`` — quoted from the Plan (the Plan's text wins for its own rows) or, for a
  script-defined row, the phase-plan acceptance it tests;
- ``Steps`` (``<br>``-separated, numbered), ``Test data``, ``Expected result``, ``Gap`` (gap
  rows the check also evidences).

The first ``/path`` in back-ticks in the steps becomes the row's deep link into the environment.
``script_ref`` is ``uat/<page>.md#<section anchor>`` (the anchor MkDocs gives the heading).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from .models import REF

COLUMNS = ("ref", "criterion", "steps", "test data", "expected result", "gap")
_HEADING = re.compile(r"^##\s+(?P<title>.+?)\s*$")
_DEEP_LINK = re.compile(r"`(?P<path>/[^`\s]*)`")
_BREAK = re.compile(r"\s*<br\s*/?>\s*", re.IGNORECASE)


class ScriptError(ValueError):
    """A script page that can't be read: names the file and line."""


@dataclass(frozen=True)
class ScriptRow:
    ref: str
    criterion: str
    steps: str
    test_data: str
    expected: str
    gap_refs: str
    script_ref: str
    deep_link: str


def slugify(title: str) -> str:
    """The anchor MkDocs (Python-Markdown toc) gives a heading."""
    value = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"[^\w\s-]", "", value).strip().lower()
    return re.sub(r"[-\s]+", "-", value)


def _cells(line: str) -> list[str]:
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|"):
        body = body[:-1]
    return [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", body)]


def _text(cell: str) -> str:
    """Table-cell markdown → plain multi-line text for the sheet."""
    return _BREAK.sub("\n", cell).strip()


def read_page(path: Path, docs_root: Path) -> list[ScriptRow]:
    rows: list[ScriptRow] = []
    anchor = ""
    header: list[str] | None = None
    page = path.relative_to(docs_root).as_posix()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        heading = _HEADING.match(line)
        if heading:
            anchor, header = slugify(heading["title"]), None
            continue
        if not line.lstrip().startswith("|"):
            header = None
            continue
        cells = _cells(line)
        lowered = [cell.lower() for cell in cells]
        if lowered and lowered[0] == "ref":
            if tuple(lowered) != COLUMNS:
                raise ScriptError(f"{page}:{number}: columns must be {', '.join(COLUMNS)}.")
            header = lowered
            continue
        if header is None or set(line.strip()) <= set("|-: "):
            continue
        if len(cells) != len(COLUMNS):
            raise ScriptError(f"{page}:{number}: {len(cells)} cells, expected {len(COLUMNS)}.")
        ref, criterion, steps, data, expected, gaps = cells
        if not REF.match(ref):
            raise ScriptError(f"{page}:{number}: {ref!r} isn't a reference like D-03b-AC1.")
        if not (criterion and steps and expected):
            raise ScriptError(
                f"{page}:{number}: {ref} needs a criterion, steps and expected result."
            )
        link = _DEEP_LINK.search(steps)
        rows.append(
            ScriptRow(
                ref=ref,
                criterion=_text(criterion),
                steps=_text(steps),
                test_data="" if data.strip() in ("", "—", "-") else _text(data),
                expected=_text(expected),
                gap_refs="" if gaps.strip() in ("", "—", "-") else gaps.strip(),
                script_ref=f"{page}#{anchor}" if anchor else page,
                deep_link=link["path"] if link else "",
            )
        )
    return rows


def read_scripts(directory: Path, docs_root: Path | None = None) -> list[ScriptRow]:
    """Every row of every script page under ``directory`` (sorted pages; refs unique)."""
    if not directory.is_dir():
        return []
    root = docs_root or directory.parent
    rows: list[ScriptRow] = []
    seen: dict[str, str] = {}
    for path in sorted(directory.glob("*.md")):
        for row in read_page(path, root):
            if row.ref in seen:
                raise ScriptError(
                    f"{row.ref} is scripted twice: {seen[row.ref]} and {row.script_ref}."
                )
            seen[row.ref] = row.script_ref
            rows.append(row)
    return rows
