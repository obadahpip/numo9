"""check_icu — ICU MessageFormat validity of the JSON catalogues and placeholder parity of the
gettext catalogues (X-01-T15, ADR-0021).

    python backend/tools/check_icu.py                    # frontend JSON + backend .po (default)
    python backend/tools/check_icu.py --json a.json --po django.po

JSON (frontend/messages/{en-CA,fr-CA}.json, mobile/locales/*.json when present), every message:
- parses as ICU MessageFormat: balanced braces, `{name}`, `{name, number|date|time[, style]}`,
  `{name, plural|selectordinal, [offset:n] key {…} … other {…}}`, `{name, select, … other {…}}`,
  apostrophe quoting ('{' and '' as in ICU);
- plural keys are CLDR categories (zero one two few many other) or `=N`; `other` is required;
- a French message uses the same argument names as the English one (no lost or invented
  `{amount}`).
.po (backend/locale/fr_CA): a translated msgstr has the same `%(name)s` placeholders as its
msgid (and msgid_plural), and no malformed `%` directive the English doesn't have; fuzzy entries
(unused at runtime, needs_review in i18n_report) are skipped.

Errors are printed `file:line: key: problem`; exit code 1 if any.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

if __package__ in (None, ""):  # executed as a script
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.i18n_catalogs import BACKEND_LOCALE_DIR, FRONTEND_MESSAGES_DIR, REPO_ROOT

PLURAL_KEYS = {"zero", "one", "two", "few", "many", "other"}
SIMPLE_TYPES = {"number", "date", "time", "spellout", "ordinal", "duration"}
NAME = re.compile(r"^[A-Za-z_][\w-]*$|^\d+$")


class IcuError(ValueError):
    pass


@dataclass
class _Parser:
    text: str
    pos: int = 0

    def error(self, message: str) -> IcuError:
        return IcuError(f"{message} at character {self.pos + 1}")

    def peek(self) -> str:
        return self.text[self.pos] if self.pos < len(self.text) else ""

    def message(self, depth: int, plural: bool) -> set[str]:
        """Parse text up to an unmatched '}' (depth > 0) or the end; returns argument names."""
        names: set[str] = set()
        while self.pos < len(self.text):
            char = self.text[self.pos]
            if char == "'":
                self._quoted()
            elif char == "{":
                self.pos += 1
                names |= self.argument(depth + 1)
            elif char == "}":
                if depth == 0:
                    raise self.error("unmatched '}'")
                return names
            else:
                self.pos += 1
        if depth > 0:
            raise self.error("missing '}'")
        return names

    def _quoted(self) -> None:
        # '' is a literal apostrophe; '{…}' quotes syntax characters; a lone ' is literal text.
        nxt = self.text[self.pos + 1 : self.pos + 2]
        if nxt == "'":
            self.pos += 2
        elif nxt in ("{", "}", "#", "|"):
            end = self.text.find("'", self.pos + 1)
            self.pos = len(self.text) if end == -1 else end + 1
        else:
            self.pos += 1

    def _word(self) -> str:
        start = self.pos
        while self.pos < len(self.text) and self.text[self.pos] not in ",{}":
            self.pos += 1
        return self.text[start : self.pos].strip()

    def argument(self, depth: int) -> set[str]:
        name = self._word()
        if not NAME.match(name):
            raise self.error(f"bad argument name {name!r}")
        if self.peek() == "}":
            self.pos += 1
            return {name}
        if self.peek() != ",":
            raise self.error(f"expected ',' or '}}' after {name!r}")
        self.pos += 1
        kind = self._word()
        if kind in ("plural", "selectordinal", "select"):
            if self.peek() != ",":
                raise self.error(f"{kind} needs its cases after ','")
            self.pos += 1
            return {name} | self._cases(kind, depth)
        if kind not in SIMPLE_TYPES:
            raise self.error(f"unknown argument type {kind!r}")
        if self.peek() == ",":
            self.pos += 1
            style_start = self.pos
            nested = 0
            while self.pos < len(self.text) and not (self.text[self.pos] == "}" and nested == 0):
                nested += {"{": 1, "}": -1}.get(self.text[self.pos], 0)
                self.pos += 1
            if not self.text[style_start : self.pos].strip():
                raise self.error("empty style")
        if self.peek() != "}":
            raise self.error("missing '}'")
        self.pos += 1
        return {name}

    def _cases(self, kind: str, depth: int) -> set[str]:
        names: set[str] = set()
        keys: list[str] = []
        while True:
            while self.peek().isspace():
                self.pos += 1
            if self.peek() == "}":
                self.pos += 1
                break
            if not self.peek():
                raise self.error("missing '}'")
            start = self.pos
            while (
                self.pos < len(self.text)
                and not self.text[self.pos].isspace()
                and self.text[self.pos] not in "{}"
            ):
                self.pos += 1
            key = self.text[start : self.pos]
            if kind != "select" and key.startswith("offset:"):
                continue
            while self.peek().isspace():
                self.pos += 1
            if self.peek() != "{":
                raise self.error(f"case {key!r} needs a message in braces")
            if kind == "select":
                if not NAME.match(key):
                    raise self.error(f"bad select key {key!r}")
            elif not (key in PLURAL_KEYS or re.fullmatch(r"=\d+", key)):
                raise self.error(f"bad {kind} key {key!r} (zero one two few many other =N)")
            if key in keys:
                raise self.error(f"case {key!r} twice")
            keys.append(key)
            self.pos += 1
            names |= self.message(depth + 1, kind != "select")
            self.pos += 1  # the case's closing '}'
        if "other" not in keys:
            raise self.error(f"{kind} needs an 'other' case")
        return names


def icu_arguments(message: str) -> set[str]:
    """Argument names of a valid ICU message; raises IcuError with the problem."""
    return _Parser(message).message(0, False)


# ---------------------------------------------------------------------------- JSON


def json_lines(path: Path) -> dict[str, int]:
    """``dotted key → line`` of a catalogue written one entry per line (json.dumps indent)."""
    lines: dict[str, int] = {}
    stack: list[str] = []
    entry = re.compile(r'^\s*"((?:[^"\\]|\\.)*)"\s*:\s*(.)')
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        match = entry.match(line)
        if match:
            key = json.loads(f'"{match.group(1)}"')
            if match.group(2) == "{":
                stack.append(key)
                if line.rstrip().endswith("}") or line.rstrip().endswith("},"):
                    stack.pop()
            else:
                lines[".".join([*stack, key])] = number
        elif line.strip().startswith("}") and stack:
            stack.pop()
    return lines


def _flatten(tree: object, prefix: str = "") -> dict[str, str]:
    flat: dict[str, str] = {}
    if isinstance(tree, dict):
        for key, value in tree.items():
            path = f"{prefix}.{key}" if prefix else key
            if isinstance(value, dict):
                flat.update(_flatten(value, path))
            else:
                flat[path] = str(value)
    return flat


def check_json(path: Path, source: dict[str, str] | None = None) -> list[str]:
    """Problems of one catalogue; ``source`` = the English catalogue for argument parity."""
    data = _flatten(json.loads(path.read_text(encoding="utf-8")))
    lines = json_lines(path)
    errors: list[str] = []
    rel = _rel(path)
    for key, message in data.items():
        where = f"{rel}:{lines.get(key, 0)}: {key}"
        try:
            names = icu_arguments(message)
        except IcuError as exc:
            errors.append(f"{where}: invalid ICU message — {exc}")
            continue
        if source is not None and key in source:
            try:
                english = icu_arguments(source[key])
            except IcuError:
                continue  # reported on the English catalogue
            if names != english:
                lost, extra = sorted(english - names), sorted(names - english)
                detail = "; ".join(
                    part
                    for part in (
                        f"missing {', '.join('{' + n + '}' for n in lost)}" if lost else "",
                        f"unknown {', '.join('{' + n + '}' for n in extra)}" if extra else "",
                    )
                    if part
                )
                errors.append(f"{where}: arguments differ from en-CA — {detail}")
    return errors


# ---------------------------------------------------------------------------- .po

PLACEHOLDER = re.compile(r"%\((\w+)\)[#0\- +]*\d*(?:\.\d+)?[sdifr]|%%|%(?!\()")


def _po_placeholders(text: str) -> tuple[set[str], list[str]]:
    names, bad = set(), []
    for match in PLACEHOLDER.finditer(text):
        if match.group(0) == "%%":
            continue
        if match.group(1) is None:
            bad.append(text[match.start() : match.start() + 3])
            continue
        names.add(match.group(1))
    return names, bad


def check_po(path: Path) -> list[str]:
    errors: list[str] = []
    rel = _rel(path)
    block: list[tuple[int, str]] = []
    text = path.read_text(encoding="utf-8").splitlines()
    for number, line in enumerate([*text, ""], start=1):
        if line.strip():
            block.append((number, line))
            continue
        if block:
            errors.extend(_check_po_entry(rel, block))
            block = []
    return errors


def _check_po_entry(rel: str, block: list[tuple[int, str]]) -> list[str]:
    fields: dict[str, tuple[int, str]] = {}
    current = None
    fuzzy = python_format = False
    for number, line in block:
        stripped = line.strip()
        if stripped.startswith("#,") and "python-format" in stripped:
            python_format = True  # %-interpolated at runtime: a stray % breaks it
        if stripped.startswith("#,") and "fuzzy" in stripped:
            fuzzy = True  # not used at runtime; reported as needs_review by i18n_report
        if stripped.startswith("#"):
            continue
        if stripped.startswith('"') and current:
            start, value = fields[current]
            fields[current] = (start, value + json.loads(stripped))
            continue
        keyword, _, rest = stripped.partition(" ")
        current = keyword
        fields[keyword] = (number, json.loads(rest.strip()) if rest.strip() else "")
    msgid = fields.get("msgid", (0, ""))[1]
    if not msgid or fuzzy:
        return []
    source = msgid + fields.get("msgid_plural", (0, ""))[1]
    wanted, source_bad = _po_placeholders(source)
    errors = []
    for keyword, (number, value) in fields.items():
        if not keyword.startswith("msgstr") or not value:
            continue
        names, bad = _po_placeholders(value)
        label = msgid if len(msgid) <= 60 else msgid[:57] + "…"
        # A literal "%" in the English too ("% of revenue") means the text isn't %-formatted.
        bad = bad if python_format and not source_bad else []
        if bad:
            errors.append(f"{rel}:{number}: {label!r}: malformed % directive {bad[0]!r}")
        if not names <= wanted:
            unknown = ", ".join(f"%({n})s" for n in sorted(names - wanted))
            errors.append(f"{rel}:{number}: {label!r}: {keyword} uses {unknown} not in the msgid")
        single_plural_form = keyword == "msgstr[0]" and "msgid_plural" in fields
        if not single_plural_form and wanted - names:
            lost = ", ".join(f"%({n})s" for n in sorted(wanted - names))
            errors.append(f"{rel}:{number}: {label!r}: {keyword} drops {lost}")
    return errors


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", type=Path, action="append", help="extra JSON catalogue")
    parser.add_argument("--po", type=Path, action="append", help="extra .po catalogue")
    args = parser.parse_args(argv)

    errors: list[str] = []
    if args.json or args.po:
        for path in args.json or []:
            errors += check_json(path)
        for path in args.po or []:
            errors += check_po(path)
    else:
        for directory in (FRONTEND_MESSAGES_DIR, REPO_ROOT / "mobile" / "locales"):
            english_file = directory / "en-CA.json"
            if not english_file.exists():
                continue
            errors += check_json(english_file)
            english = _flatten(json.loads(english_file.read_text(encoding="utf-8")))
            french_file = directory / "fr-CA.json"
            if french_file.exists():
                errors += check_json(french_file, english)
        errors += check_po(BACKEND_LOCALE_DIR / "fr_CA" / "LC_MESSAGES" / "django.po")

    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    if errors:
        print(f"check_icu: {len(errors)} error(s)", file=sys.stderr)
        return 1
    print("check_icu: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
