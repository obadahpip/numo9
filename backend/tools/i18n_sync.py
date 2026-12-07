"""i18n_sync — catalogue sync: extract, merge, track translation status, exchange XLIFF 2.0
(X-01-T13, ADR-0021). Entry point: ``scripts/i18n/sync_catalogues.py``.

Status per key lives in ``i18n/state/<surface>.json`` — ``{key: {"hash", "status"}}`` with
``hash`` = SHA-256 (12 hex) of the English source the French was made from:

- ``missing``       no French (absent, empty, or still the English placeholder — except a text
                    that is the same in French by design: only placeholders and punctuation, or
                    a key listed in ``i18n/same-in-french.json`` with the reviewer's reason,
                    X-03-T12);
- ``translated``    French present for the current English;
- ``needs_review``  French present but the **English changed since** (hash differs) — or a
                    gettext entry marked ``fuzzy``;
- ``approved``      reviewed by the glossary reviewer (set by the TMS / workbench); kept until
                    the English changes, then ``needs_review``.

Surfaces: ``frontend`` (ICU JSON, frontend/messages) and ``backend`` (gettext .po). Exchange
files: ``build/i18n/<surface>.fr-CA.xlf`` (XLIFF 2.0; generated, not committed); ``import_xliff``
writes translators' targets back into the French catalogue.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET

if __package__ in (None, ""):  # executed as a script
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.i18n_catalogs import (
    BACKEND_LOCALE_DIR,
    FRONTEND_MESSAGES_DIR,
    REPO_ROOT,
    load_json_catalogue,
    parse_po,
)

STATE_DIR = REPO_ROOT / "i18n" / "state"
#: Keys whose French is the same text as the English by design (Documents, Total, Messages…),
#: reviewed one by one with a reason (X-03-T12): ``{"frontend": {key: reason}, "backend": {…}}``.
SAME_IN_FRENCH_FILE = REPO_ROOT / "i18n" / "same-in-french.json"
_PLACEHOLDERS = re.compile(r"\{[^{}]*\}|%\([^)]*\)[sdif]|%[sd]|<[^>]+>")


def same_in_french_keys(path: Path = SAME_IN_FRENCH_FILE) -> set[str]:
    if not path.exists():
        return set()
    data = json.loads(path.read_text(encoding="utf-8"))
    return {key for surface in data.values() for key in surface}


_SAME_IN_FRENCH = same_in_french_keys()


def has_words(text: str) -> bool:
    """Whether a message has words of its own (not only placeholders, numbers, punctuation)."""
    return bool(re.search(r"[A-Za-zÀ-ÿ]{2,}", _PLACEHOLDERS.sub(" ", text)))


def same_by_design(entry: Entry) -> bool:
    """A French text identical to the English that is correct French (X-03-T12)."""
    return (
        entry.key in _SAME_IN_FRENCH
        or entry.source in _SAME_IN_FRENCH
        or not has_words(entry.source)
    )


XLIFF_DIR = REPO_ROOT / "build" / "i18n"
STATUSES = ("missing", "translated", "needs_review", "approved")
XLIFF_NS = "urn:oasis:names:tc:xliff:document:2.0"
# Numo9 status → XLIFF 2.0 segment state (needs_review keeps "translated" + a subState).
XLIFF_STATE = {
    "missing": "initial",
    "translated": "translated",
    "needs_review": "translated",
    "approved": "final",
}


def source_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8] if text else ""


@dataclass(frozen=True)
class Entry:
    key: str
    source: str
    target: str
    fuzzy: bool = False


# ---------------------------------------------------------------------------- readers


def frontend_entries(messages_dir: Path = FRONTEND_MESSAGES_DIR) -> list[Entry]:
    en = load_json_catalogue(messages_dir / "en-CA.json")
    fr = load_json_catalogue(messages_dir / "fr-CA.json")
    return [Entry(key, en[key], fr.get(key, "")) for key in sorted(en)]


_FUZZY = re.compile(r"^#,.*\bfuzzy\b", re.MULTILINE)


def _fuzzy_keys(text: str) -> set[str]:
    """Keys of entries flagged ``#, fuzzy`` (parse_po drops comments)."""
    keys: set[str] = set()
    for block in re.split(r"\n\s*\n", text):
        if _FUZZY.search(block):
            parsed = parse_po(block + "\n")
            keys.update(entry.key for entry in parsed)
    return keys


def backend_entries(locale_dir: Path = BACKEND_LOCALE_DIR) -> list[Entry]:
    text = (locale_dir / "fr_CA" / "LC_MESSAGES" / "django.po").read_text(encoding="utf-8")
    fuzzy = _fuzzy_keys(text)
    entries = []
    for entry in parse_po(text):
        source = (
            entry.msgid if entry.msgid_plural is None else f"{entry.msgid}\n{entry.msgid_plural}"
        )
        target = "\n".join(entry.msgstr) if all(entry.msgstr) else ""
        entries.append(Entry(_unit_id(entry.key), source, target, entry.key in fuzzy))
    return sorted(entries, key=lambda e: e.key)


# ---------------------------------------------------------------------------- state


_CODE = {"translated": "t", "needs_review": "r", "approved": "a"}
_STATUS = {code: status for status, code in _CODE.items()}


def load_state(path: Path) -> dict[str, dict[str, str]]:
    """State file: one line per key ``"key": "<en hash>/<fr hash>/<t|r|a>"``; keys without a
    line are ``missing`` (derived from the catalogues, so not stored)."""
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    state: dict[str, dict[str, str]] = {}
    for key, value in raw.items():
        en, fr, code = str(value).split("/")
        state[key] = {"hash": en, "fr": fr, "status": _STATUS[code]}
    return state


def write_state(path: Path, state: dict[str, dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"{json.dumps(key, ensure_ascii=False)}: "
        f'"{value["hash"]}/{value["fr"]}/{_CODE[value["status"]]}"'
        for key, value in sorted(state.items())
        if value["status"] != "missing"
    ]
    path.write_text("{\n" + ",\n".join(lines) + ("\n" if lines else "") + "}\n", encoding="utf-8")


def merge_state(
    entries: Iterable[Entry], previous: dict[str, dict[str, str]]
) -> dict[str, dict[str, str]]:
    """New state from the current catalogues and the previous state (module docstring).

    Each key keeps ``hash`` (the English the French was made from) and ``fr`` (hash of that
    French). English changed and French not → ``needs_review`` (``hash`` stays the old one until
    the French is edited); English and French both changed → ``translated``.
    """
    state: dict[str, dict[str, str]] = {}
    for entry in entries:
        current, french = source_hash(entry.source), source_hash(entry.target)
        before = previous.get(entry.key)
        untranslated = not entry.target.strip() or (
            entry.target == entry.source
            and not (before and before.get("status") == "approved")
            and not same_by_design(entry)
        )
        if untranslated:
            state[entry.key] = {"hash": current, "fr": "", "status": "missing"}
        elif entry.fuzzy:
            state[entry.key] = {"hash": current, "fr": french, "status": "needs_review"}
        elif before is None or before.get("status") == "missing":
            state[entry.key] = {"hash": current, "fr": french, "status": "translated"}
        elif before.get("hash") != current and before.get("fr") == french:
            # The English changed after the French was made: keep the French, flag it.
            state[entry.key] = {"hash": before["hash"], "fr": french, "status": "needs_review"}
        elif (
            before.get("hash") != current
            or before.get("fr") != french
            and before.get("status") == "approved"
        ):
            state[entry.key] = {"hash": current, "fr": french, "status": "translated"}
        else:
            state[entry.key] = {"hash": current, "fr": french, "status": before["status"]}
    return state


def set_status(path: Path, key: str, status: str) -> None:
    """Record a reviewer's decision (``approved``) or a manual flag for one key."""
    if status not in STATUSES:
        raise ValueError(f"unknown status {status!r}")
    state = load_state(path)
    if key not in state:
        raise KeyError(key)
    state[key]["status"] = status
    write_state(path, state)


def counts(state: dict[str, dict[str, str]]) -> dict[str, int]:
    result = dict.fromkeys(STATUSES, 0)
    for value in state.values():
        result[value["status"]] = result.get(value["status"], 0) + 1
    result["total"] = len(state)
    return result


# ---------------------------------------------------------------------------- XLIFF 2.0


def to_xliff(surface: str, entries: Iterable[Entry], state: dict[str, dict[str, str]]) -> str:
    ET.register_namespace("", XLIFF_NS)
    root = ET.Element(
        f"{{{XLIFF_NS}}}xliff", {"version": "2.0", "srcLang": "en-CA", "trgLang": "fr-CA"}
    )
    file = ET.SubElement(root, f"{{{XLIFF_NS}}}file", {"id": surface})
    for entry in entries:
        status = state.get(entry.key, {}).get("status", "missing")
        unit = ET.SubElement(file, f"{{{XLIFF_NS}}}unit", {"id": _unit_id(entry.key)})
        if entry.key != _unit_id(entry.key):
            unit.set("name", entry.key)
        attrs = {"state": XLIFF_STATE[status]}
        if status == "needs_review":
            attrs["subState"] = "numo9:needs_review"
        segment = ET.SubElement(unit, f"{{{XLIFF_NS}}}segment", attrs)
        ET.SubElement(segment, f"{{{XLIFF_NS}}}source").text = entry.source
        if status != "missing":
            ET.SubElement(segment, f"{{{XLIFF_NS}}}target").text = entry.target
    ET.indent(root, space=" ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


def _unit_id(key: str) -> str:
    """XLIFF ids are NMTOKENs: frontend keys are; gettext msgids get a stable hash id."""
    if re.fullmatch(r"[A-Za-z0-9._-]+", key):
        return key
    return "po-" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def read_xliff(text: str) -> dict[str, str]:
    """``{key: target}`` of the translated units of an XLIFF 2.0 file (``name`` or ``id``)."""
    root = ET.fromstring(text)  # noqa: S314 — files we generated, returned by translators
    ns = {"x": XLIFF_NS}
    result: dict[str, str] = {}
    for unit in root.iterfind(".//x:unit", ns):
        target = unit.find("x:segment/x:target", ns)
        if target is not None and (target.text or "").strip():
            result[unit.get("name") or unit.get("id") or ""] = target.text or ""
    return result


def import_frontend_xliff(text: str, messages_dir: Path = FRONTEND_MESSAGES_DIR) -> int:
    """Write translators' French into fr-CA.json (only keys that exist in en-CA). Returns count."""
    targets = read_xliff(text)
    path = messages_dir / "fr-CA.json"
    tree = json.loads(path.read_text(encoding="utf-8"))
    english = load_json_catalogue(messages_dir / "en-CA.json")
    written = 0
    for key, value in targets.items():
        if key not in english:
            continue
        node = tree
        *parents, leaf = key.split(".")
        for part in parents:
            node = node.setdefault(part, {})
        if node.get(leaf) != value:
            node[leaf] = value
            written += 1
    path.write_text(json.dumps(tree, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return written


# ---------------------------------------------------------------------------- extraction


def extract(repo: Path = REPO_ROOT) -> None:
    """formatjs extract (+ add new keys to both catalogues) and Django makemessages."""
    commands = [
        ["pnpm", "--filter", "@numo9/frontend", "run", "i18n:extract"],
        [
            sys.executable,
            "backend/tools/check_i18n.py",
            "frontend",
            "--extracted",
            "frontend/.i18n/extracted.json",
            "--write",
        ],
    ]
    for command in commands:
        subprocess.run(command, cwd=repo, check=True)  # noqa: S603 — fixed commands
    subprocess.run(  # noqa: S603 — fixed command
        [
            sys.executable,
            "manage.py",
            "makemessages",
            "-l",
            "en_CA",
            "-l",
            "fr_CA",
            "--no-location",
            "--no-wrap",
        ],
        cwd=repo / "backend",
        check=True,
    )


SURFACES = {"frontend": frontend_entries, "backend": backend_entries}


def sync(
    surfaces: Iterable[str] = SURFACES,
    *,
    state_dir: Path = STATE_DIR,
    xliff_dir: Path | None = XLIFF_DIR,
) -> dict[str, dict[str, int]]:
    """Merge every surface's state and (optionally) write its XLIFF. Returns counts."""
    report: dict[str, dict[str, int]] = {}
    for surface in surfaces:
        entries = SURFACES[surface]()
        path = state_dir / f"{surface}.json"
        state = merge_state(entries, load_state(path))
        write_state(path, state)
        if xliff_dir is not None:
            xliff_dir.mkdir(parents=True, exist_ok=True)
            (xliff_dir / f"{surface}.fr-CA.xlf").write_text(
                to_xliff(surface, entries, state), encoding="utf-8"
            )
        report[surface] = counts(state)
    return report
