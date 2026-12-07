"""fr_qa — French catalogue QA: typography and consistency (X-02-T47).

    python backend/tools/fr_qa.py            # report; exit 1 on a typography error
    python backend/tools/fr_qa.py --fix      # fix the mechanical typography in place
    python backend/tools/fr_qa.py --json     # machine-readable report

Scans the French texts people read: the msgstr of backend/locale/fr_CA/LC_MESSAGES/django.po,
the values of frontend/messages/fr-CA.json and the French email templates (*.fr-ca.*). The text
of placeholders (``%(name)s``, ``{amount}``), template tags, HTML tags and URLs is never touched.

**Typography (errors; ``--fix`` repairs them)**: house rules, docs/i18n/sources.md:

- ``colon``: a no-break space (U+00A0) before ":" (« Montant dû : »);
- ``guillemets``: a no-break space inside « »;
- ``number_unit``: a no-break space between a number and % or $ (« 13 % », « 1 234,56 $ »);
- ``apostrophe``: the typographic apostrophe ’ between letters (« l’organisation »). An ASCII
  apostrophe elsewhere is left alone, because in ICU it quotes ``{`` and ``}``;
- ``space_before``: no space before ; ? ! (Quebec usage, Office québécois de la langue
  française), so « Des questions? ».

**Consistency (warnings, never fixed)**:

- ``term``: a message whose English text is exactly a core glossary term (Invoice, Quote, Credit
  note, Statement…) but whose French is not the glossary's term;
- ``variants``: the same short English label (up to three words) translated in more than one
  way between the backend and frontend catalogues.

LanguageTool, a grammar and spelling checker, needs its server or the network, which this
environment doesn't have. Run it separately on the export ``--dump`` writes (one French text per
line).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PO = ROOT / "backend" / "locale" / "fr_CA" / "LC_MESSAGES" / "django.po"
EN_PO = ROOT / "backend" / "locale" / "en_CA" / "LC_MESSAGES" / "django.po"
FR_JSON = ROOT / "frontend" / "messages" / "fr-CA.json"
EN_JSON = ROOT / "frontend" / "messages" / "en-CA.json"
NBSP = "\u00a0"
NNBSP = "\u202f"
SPACES = NBSP + NNBSP

#: Placeholders, tags, URLs, escapes: kept as they are.
#: ICU: only the simple arguments ({name}, {n, number}) are protected; the text of plural and
#: select branches is checked like any other text.
PROTECTED = re.compile(
    r"(%\(\w+\)[sdif]|%[sd]|\{\{.*?\}\}|\{%.*?%\}|<[^>]*>|https?://\S+|\\[t\"\\]"
    r"|\{\w+(?:\s*,\s*(?:number|date|time)(?:\s*,\s*[\w:]+)?)?\})"
)

#: English term → the glossary's French (exact messages only).
TERMS = {
    "Invoice": "Facture",
    "Invoices": "Factures",
    "Quote": "Soumission",
    "Quotes": "Soumissions",
    "Credit note": "Note de crédit",
    "Credit notes": "Notes de crédit",
    "Statement": "État de compte",
    "Purchase order": "Bon de commande",
    "Purchase orders": "Bons de commande",
    "Email": "Courriel",
    "Due date": "Date d’échéance",
    "Amount due": "Montant dû",
    "Subtotal": "Sous-total",
    "Chart of accounts": "Plan comptable",
    "Bank reconciliation": "Rapprochement bancaire",
    "Remittance advice": "Avis de paiement",
}

RULES: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("colon", re.compile(rf"(?<=\S)(?<![{SPACES}/:])[ ]?:(?=[\s]|$)"), NBSP + ":"),
    ("guillemets", re.compile(rf"«[ ]?(?=[^{SPACES}])"), "«" + NBSP),
    ("guillemets", re.compile(rf"(?<=[^{SPACES}])[ ]?»"), NBSP + "»"),
    ("number_unit", re.compile("(?<=[\\d\ue000])[ ]?(?=[%$](?!\\w))"), NBSP),
    # Between letters, or before a placeholder ("d'{name}": in ICU an ASCII ' before { would
    # quote the brace and print "{name}" literally).
    ("apostrophe", re.compile("(?<=[A-Za-zÀ-ÿ])'(?=[A-Za-zÀ-ÿ\ue000])"), "’"),
    ("space_before", re.compile(r"(?<=[A-Za-zÀ-ÿ0-9»)])[ ]+(?=[;?!](?:\s|$))"), ""),
)


def _segments(text: str) -> Iterator[tuple[bool, str]]:
    """(is_text, part): the literal parts of ``text`` between protected ones."""
    last = 0
    for match in PROTECTED.finditer(text):
        if match.start() > last:
            yield True, text[last : match.start()]
        yield False, match.group(0)
        last = match.end()
    if last < len(text):
        yield True, text[last:]


def _join_protected(text: str) -> tuple[str, list[str]]:
    """``text`` with each protected part replaced by U+E000 (a letter-like marker), so the rules
    see "{amount} %" as "x %", plus the parts to put back."""
    kept: list[str] = []
    out = []
    for is_text, part in _segments(text):
        if is_text:
            out.append(part)
        else:
            kept.append(part)
            out.append("\ue000")
    return "".join(out), kept


def _split_protected(text: str, kept: list[str]) -> str:
    parts = text.split("\ue000")
    return "".join(p + (kept[i] if i < len(kept) else "") for i, p in enumerate(parts))


def problems_of(text: str) -> list[str]:
    flat, _kept = _join_protected(text.replace("\\n", "\n"))
    return sorted({name for name, pattern, _r in RULES if pattern.search(flat)})


def fix(text: str) -> str:
    """``text`` with the typography rules applied. An escaped ``\\n`` (.po) counts as a line
    end, so "Total :\\n" is fixed too."""
    escaped = "\\n" in text
    flat, kept = _join_protected(text.replace("\\n", "\n") if escaped else text)
    for _name, pattern, replacement in RULES:
        flat = pattern.sub(replacement, flat)
    fixed = _split_protected(flat, kept)
    return fixed.replace("\n", "\\n") if escaped else fixed


# ---- the catalogues ------------------------------------------------------------------------


def _po_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").split("\n")


def po_strings(path: Path = PO) -> Iterator[tuple[int, str, str]]:
    """(line number, msgid, msgstr line content) of every live msgstr line (header skipped)."""
    lines = _po_lines(path)
    msgid, in_id, in_str = "", False, False
    for number, line in enumerate(lines):
        if line.startswith("#") or not line.strip():
            in_id = in_str = False
            if not line.strip():
                msgid = ""
            continue
        if line.startswith("msgid "):
            in_id, in_str = True, False
            msgid = _unquote(line[6:])
            continue
        if line.startswith(("msgid_plural ", "msgctxt ")):
            in_id, in_str = line.startswith("msgid_plural"), False
            continue
        if line.startswith("msgstr"):
            in_id, in_str = False, True
            content = line.split(" ", 1)[1]
            if msgid:
                yield number, msgid, _unquote(content)
            continue
        if line.startswith('"'):
            if in_id:
                msgid += _unquote(line)
            elif in_str and msgid:
                yield number, msgid, _unquote(line)


def _unquote(raw: str) -> str:
    raw = raw.strip()
    return raw[1:-1] if raw.startswith('"') and raw.endswith('"') else raw


def fix_po(path: Path = PO) -> int:
    lines = _po_lines(path)
    changed = 0
    for number, _msgid, content in list(po_strings(path)):
        fixed = fix(content)
        if fixed != content:
            line = lines[number]
            prefix = line[: line.index('"')]
            lines[number] = f'{prefix}"{fixed}"'
            changed += 1
    if changed:
        path.write_text("\n".join(lines), encoding="utf-8")
    return changed


def _walk(data: dict[str, object], prefix: str = "") -> Iterator[tuple[str, str]]:
    for key, value in data.items():
        if isinstance(value, dict):
            yield from _walk(value, f"{prefix}{key}.")
        elif isinstance(value, str):
            yield f"{prefix}{key}", value


def _set(data: dict[str, object], key: str, value: str) -> None:
    *parents, last = key.split(".")
    node: dict[str, object] = data
    for part in parents:
        child = node[part]
        if not isinstance(child, dict):
            raise TypeError(key)
        node = child
    node[last] = value


def json_strings(path: Path = FR_JSON) -> Iterator[tuple[str, str]]:
    yield from _walk(json.loads(path.read_text(encoding="utf-8")))


def fix_json(path: Path = FR_JSON) -> int:
    data = json.loads(path.read_text(encoding="utf-8"))
    changed = 0
    for key, value in list(_walk(data)):
        fixed = fix(value)
        if fixed != value:
            _set(data, key, fixed)
            changed += 1
    if changed:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return changed


def email_templates() -> list[Path]:
    return sorted(ROOT.glob("backend/numo9/*/templates/email/*/*.fr-ca.*"))


# ---- consistency ----------------------------------------------------------------------------


def _english_po() -> dict[str, str]:
    """msgid → French msgstr (singular, no context), from the fr_CA catalogue."""
    found: dict[str, str] = {}
    for _n, msgid, value in po_strings(PO):
        found[msgid] = found.get(msgid, "") + value
    return found


def consistency() -> list[dict[str, str]]:
    warnings: list[dict[str, str]] = []
    backend = _english_po()
    english = dict(_walk(json.loads(EN_JSON.read_text(encoding="utf-8"))))
    french = dict(json_strings())
    pairs = [("backend", e, f) for e, f in backend.items()] + [
        ("frontend", english[k], french.get(k, "")) for k in english
    ]
    variants: dict[str, set[str]] = defaultdict(set)
    for where, en, fr in pairs:
        if en in TERMS and fr and fr != TERMS[en] and fr.lower() != TERMS[en].lower():
            warnings.append({"kind": "term", "where": where, "en": en, "fr": fr, "want": TERMS[en]})
        if fr and fr != en and len(en.split()) <= 3 and "{" not in en and "%" not in en:
            variants[en].add(fr.replace(NBSP, " "))
    for en, found in sorted(variants.items()):
        if len(found) > 1 and en in TERMS:
            warnings.append({"kind": "variants", "en": en, "fr": " | ".join(sorted(found))})
    return warnings


# ---- report --------------------------------------------------------------------------------


def report() -> dict[str, object]:
    errors: list[dict[str, str]] = []
    for number, msgid, value in po_strings():
        for problem in problems_of(value):
            errors.append({"file": "django.po", "where": str(number + 1), "rule": problem,
                           "en": msgid[:80], "fr": value[:120]})  # fmt: skip
    for key, value in json_strings():
        for problem in problems_of(value):
            errors.append({"file": "fr-CA.json", "where": key, "rule": problem, "fr": value[:120]})
    for path in email_templates():
        text = re.sub(r"\{%.*?%\}|\{\{.*?\}\}|<[^>]*>", "x", path.read_text(encoding="utf-8"))
        for number, line in enumerate(text.splitlines()):
            for problem in problems_of(line):
                errors.append({"file": str(path.relative_to(ROOT)), "where": str(number + 1),
                               "rule": problem, "fr": line.strip()[:120]})  # fmt: skip
    return {"errors": errors, "warnings": consistency()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fix", action="store_true", help="fix the typography in place")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument("--dump", type=Path, help="write every French text, one per line")
    args = parser.parse_args(argv)
    if args.fix:
        print(f"fr_qa: fixed {fix_po()} .po lines and {fix_json()} fr-CA.json values")
    if args.dump:
        texts = [v for _n, _m, v in po_strings()] + [v for _k, v in json_strings()]
        args.dump.write_text("\n".join(t.replace("\\n", " ") for t in texts) + "\n", "utf-8")
    found = report()
    errors, warnings = found["errors"], found["warnings"]
    if not isinstance(errors, list) or not isinstance(warnings, list):
        raise TypeError("report")
    if args.json:
        print(json.dumps(found, ensure_ascii=False, indent=2))
    else:
        for error in errors[:200]:
            print(f"error: {error['file']}:{error['where']}: {error['rule']}: {error['fr']}")
        for warning in warnings:
            print(f"warning: {warning['kind']}: {warning['en']!r} → {warning['fr']!r}")
        print(f"fr_qa: {len(errors)} typography error(s), {len(warnings)} consistency warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
