"""T-01-T54 — i18n of the importer's backend texts (messages, refusals, report headers,
notifications): every gettext msgid of numo9.xero_import (and the payroll YTD opening it adds) is
in the en-CA and fr-CA catalogues, translated (not empty, not fuzzy) in fr-CA with the same
placeholders."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
SOURCES = [
    *sorted((BACKEND / "numo9" / "xero_import").rglob("*.py")),
    BACKEND / "numo9" / "payroll" / "ytd_opening.py",
]
CALLS = {"_", "gettext", "gettext_lazy", "_l"}


def msgids() -> set[str]:
    found: set[str] = set()
    for path in SOURCES:
        for node in ast.walk(ast.parse(path.read_text())):
            name = getattr(node, "func", None)
            name = getattr(name, "id", getattr(name, "attr", ""))
            if isinstance(node, ast.Call) and name in CALLS and node.args:
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    found.add(first.value)
    return found


def catalogue(lang: str) -> dict[str, tuple[str, bool]]:
    text = (BACKEND / "locale" / lang / "LC_MESSAGES" / "django.po").read_text(encoding="utf-8")
    entries: dict[str, tuple[str, bool]] = {}
    for block in text.split("\n\n"):
        msgid = re.search(r'^msgid (".*")$', block, re.M)
        msgstr = re.search(r'^msgstr (".*")$', block, re.M)
        if msgid and msgstr and not re.search(r"^msgid_plural", block, re.M):
            entries[json.loads(msgid.group(1))] = (json.loads(msgstr.group(1)), "fuzzy" in block)
    return entries


def placeholders(text: str) -> list[str]:
    return sorted(re.findall(r"%\((\w+)\)s", text))


def test_every_importer_text_is_translated() -> None:
    ids = msgids()
    assert len(ids) > 350
    english, french = catalogue("en_CA"), catalogue("fr_CA")
    missing = sorted(i for i in ids if i not in english or i not in french)
    assert missing == []
    untranslated = sorted(i for i in ids if not french[i][0] or french[i][1])
    assert untranslated == []
    mismatched = sorted(i for i in ids if placeholders(french[i][0]) != placeholders(i))
    assert mismatched == []
