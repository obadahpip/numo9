"""Read the UAT rows out of the Project Plan (T-02-T02).

``plan_rows(text)`` turns ``docs/Numo9_Project_Plan.md`` into the sheet's baseline rows:

- **§3 acceptance criteria** — every task card (``**D-03b · Invoice revisions …**``) of every
  ``### Component X`` section. The card's acceptance text — after ``Acceptance:``, ``Added
  acceptance:``, ``Acceptance unchanged plus:`` or inside ``Acceptance unchanged (…)`` — is split
  into one criterion per clause (``;`` outside brackets) and keyed ``<ID>-AC<n>`` in the Plan's
  order: ``D-03b-AC1`` … ``D-03b-AC5``. Criteria are quoted verbatim (T-02 risk "scope disputes →
  criteria quoted verbatim from Plan"); only the closing full stop is dropped. A card listing
  several deliverables on one line (``**J-01 …**, **J-02 …**``) is keyed by its first ID; a card
  without acceptance text of its own ("as v1.0", "Acceptance unchanged.") gives no plan row —
  its UAT script supplies the rows (``source = script``).
- **§4 gap rows** — every row of the Xero gap closure matrix, ``gap-01`` … ``gap-61``: the gap
  and its observable closing behaviour, with the closing tasks.

``phase_of(phase_plans_dir)`` maps each deliverable to the phase whose plan has its card
(``### D-03b · …``), so a run only gets the rows delivered by its phase.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

#: Sheet order of the components (Plan §2) — FN (Finance, Phase 2) after H; gap rows last.
COMPONENT_ORDER: tuple[str, ...] = (
    *("A", "U", "V", "B", "C", "D", "E", "F", "G", "H", "FN", "I", "J", "K", "L"),
    *("M", "N", "O", "P", "Q", "R", "S", "T", "W", "X", "Y", "GAP"),
)

_COMPONENT = re.compile(r"^### Component (?P<letter>[A-Z]{1,2}) ")
_CARD = re.compile(r"^\*\*(?P<id>[A-Z]{1,2}-\d{2}[a-z]?) · ")
_MARKERS = (
    re.compile(r"Acceptance unchanged \((?P<text>.*)\)\.?\s*$"),
    re.compile(r"(?:Added acceptance|Acceptance unchanged plus|Acceptance)\s*:\s*(?P<text>.*)$"),
)
_GAP_ROW = re.compile(r"^\|\s*(?P<n>\d{1,2})\s*\|")
_DELIVERABLE = re.compile(r"^(?P<component>[A-Z]{1,2})-\d{2}[a-z]?$")
_PHASE_CARD = re.compile(r"^### (?P<id>[A-Z]{1,2}-\d{2}[a-z]?)(?: \(prov\.\))? · ", re.MULTILINE)
_PHASE_FILE = re.compile(r"^Phase_(?P<phase>\d|H)_")


@dataclass(frozen=True)
class PlanRow:
    ref: str
    component: str
    deliverable: str
    kind: str  # "criterion" | "gap"
    criterion: str
    gap_refs: str = ""
    closing_tasks: tuple[str, ...] = field(default=())


def component_of(deliverable: str) -> str:
    match = _DELIVERABLE.match(deliverable)
    if not match:
        raise ValueError(f"{deliverable!r} isn't a deliverable ID like D-03b.")
    return match["component"]


def split_clauses(text: str) -> list[str]:
    """``a; b (c; d); e.`` → ``["a", "b (c; d)", "e"]`` — semicolons outside brackets."""
    parts: list[str] = []
    current: list[str] = []
    depth = 0
    for char in text:
        if char in "([":
            depth += 1
        elif char in ")]":
            depth = max(0, depth - 1)
        if char == ";" and depth == 0:
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
    parts.append("".join(current))
    return [clause for clause in (part.strip().rstrip(".").strip() for part in parts) if clause]


def acceptance_text(card: str) -> str:
    for line in card.splitlines():
        for marker in _MARKERS:
            found = marker.search(line)
            if found:
                return found["text"].strip()
    return ""


def _section(text: str, start: str, end: str) -> list[str]:
    lines = text.splitlines()
    begin = next(i for i, line in enumerate(lines) if line.startswith(start))
    stop = next(i for i, line in enumerate(lines) if i > begin and line.startswith(end))
    return lines[begin + 1 : stop]


def criteria(text: str) -> list[PlanRow]:
    rows: list[PlanRow] = []
    component = ""
    cards: list[tuple[str, str, list[str]]] = []
    for line in _section(text, "## 3. PLAN", "## 4. "):
        heading = _COMPONENT.match(line)
        if heading:
            component = heading["letter"]
            continue
        card = _CARD.match(line)
        if card and component:
            cards.append((component, card["id"], [line]))
        elif cards and not line.startswith("---"):
            cards[-1][2].append(line)
    for letter, deliverable, lines in cards:
        for n, clause in enumerate(split_clauses(acceptance_text("\n".join(lines))), start=1):
            rows.append(PlanRow(f"{deliverable}-AC{n}", letter, deliverable, "criterion", clause))
    return rows


def gap_rows(text: str) -> list[PlanRow]:
    rows = []
    for line in _section(text, "## 4. ", "## 5. "):
        found = _GAP_ROW.match(line)
        if not found:
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        number, teardown, gap, tasks, closing = cells[:5]
        ref = f"gap-{int(number):02d}"
        criterion = f"{gap} (teardown {teardown}) → {closing}"
        closing_tasks = tuple(task.strip() for task in tasks.split(",") if task.strip())
        rows.append(PlanRow(ref, "GAP", "", "gap", criterion, ref, closing_tasks))
    return rows


def plan_rows(text: str) -> list[PlanRow]:
    """Every §3 criterion and every §4 gap row of the Plan, in sheet order."""
    return criteria(text) + gap_rows(text)


def phase_of(phase_plans: Path) -> dict[str, int]:
    """Deliverable ID → delivery phase (``Phase_2_…md`` → 2; hypercare ``Phase_H`` → 9)."""
    phases: dict[str, int] = {}
    for path in sorted(phase_plans.glob("Phase_*.md")):
        found = _PHASE_FILE.match(path.name)
        if not found:
            continue
        phase = 9 if found["phase"] == "H" else int(found["phase"])
        for card in _PHASE_CARD.finditer(path.read_text(encoding="utf-8")):
            phases.setdefault(card["id"], phase)
    return phases
