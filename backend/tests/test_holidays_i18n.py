"""N-13-T13 — i18n of statutory holiday and vacation pay: every message en-CA / fr-CA, Canadian
terms ("vacation pay", "statutory holiday pay"; never "annual leave", "congés payés").

Acceptance: the gate passes. Here: every translatable string of ``numo9/holidays`` (calendar,
stat-pay rules, eligibility, calculator, premium, run integration, vacation pay, APIs,
permissions) and the vacation pay modes of ``numo9.leave`` is in both catalogues with a real
(non-empty, non-fuzzy) French translation; no banned en-CA term in the English, no France-French
leave term in the French; the payout descriptions and the panel's reasons read in French; the
frontend payroll.holidays.* keys exist in both catalogues and the French is translated.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

from django.utils import translation

from numo9.leave.models import VacationPayMode
from tools import check_glossary
from tools.i18n_catalogs import load_po, parse_po

BACKEND = Path(__file__).resolve().parents[1]
HOLIDAYS = BACKEND / "numo9" / "holidays"
FRONTEND = BACKEND.parent / "frontend" / "messages"
PO = {lang: BACKEND / "locale" / lang / "LC_MESSAGES" / "django.po" for lang in ("en_CA", "fr_CA")}
GETTEXT = {"_", "gettext", "gettext_lazy"}
FRENCH_BANNED = re.compile(r"cong[ée]s? annuels?|cong[ée]s pay[ée]s", re.IGNORECASE)


def holidays_msgids() -> set[str]:
    keys: set[str] = set()
    for path in HOLIDAYS.rglob("*.py"):
        if "migrations" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
                continue
            if node.func.id in GETTEXT and node.args:
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    keys.add(first.value)
    return keys


def fuzzy_keys(path: Path) -> set[str]:
    keys: set[str] = set()
    for block in path.read_text(encoding="utf-8").split("\n\n"):
        if re.search(r"^#,.*\bfuzzy\b", block, re.MULTILINE):
            keys.update(entry.key for entry in parse_po(block))
    return keys


def test_every_holidays_string_is_translated_to_french() -> None:
    keys = holidays_msgids() | {str(label) for _value, label in VacationPayMode.choices}
    assert len(keys) > 100
    assert "Vacation pay on termination" in keys and "Holiday premium" in keys
    english = {e.key for e in load_po(PO["en_CA"])}
    french = {e.key: e for e in load_po(PO["fr_CA"])}
    assert keys - english == set(), "run makemessages"
    assert keys - set(french) == set(), "run makemessages"
    assert sorted(k for k in keys if not french[k].msgstr or not french[k].msgstr[0]) == []
    assert sorted(keys & fuzzy_keys(PO["fr_CA"])) == []


def test_canadian_terms_in_english_and_french() -> None:
    keys = holidays_msgids()
    terms = check_glossary.load_glossary()
    assert check_glossary.scan({k: k for k in keys}, terms, "holidays") == []
    french = {e.key: e.msgstr[0] for e in load_po(PO["fr_CA"]) if e.key in keys}
    assert [k for k, text in french.items() if FRENCH_BANNED.search(text)] == []


def test_vacation_pay_modes_and_payout_lines_read_in_french() -> None:
    from django.utils.translation import gettext as _

    with translation.override("fr-ca"):
        assert (
            str(VacationPayMode.EACH_PERIOD.label)
            == "Payer à chaque paie (sur chaque talon de paie)"
        )
        assert _("Vacation pay on termination") == "Paie de vacances à la cessation d’emploi"
        assert _("Vacation pay %(rate)s %% of %(base)s") % {"rate": "4", "base": "2 615,38"} == (
            "Paie de vacances 4 % de 2 615,38"
        )
        assert _("Holiday premium") == "Prime de jour férié"


def test_frontend_keys_in_both_catalogues() -> None:
    def flat(node: dict[str, object], prefix: str = "") -> dict[str, str]:
        out: dict[str, str] = {}
        for key, value in node.items():
            path = f"{prefix}.{key}" if prefix else key
            if isinstance(value, dict):
                out.update(flat(value, path))
            else:
                out[path] = str(value)
        return out

    en = flat(json.loads((FRONTEND / "en-CA.json").read_text(encoding="utf-8")))
    fr = flat(json.loads((FRONTEND / "fr-CA.json").read_text(encoding="utf-8")))
    keys = {k for k in en if k.startswith("payroll.holidays.")}
    assert len(keys) >= 70
    assert keys <= set(fr)
    same = sorted(k for k in keys if fr[k] == en[k] and any(c.isalpha() for c in en[k]))
    # Proper nouns / symbols identical in both languages are allowed.
    assert set(same) <= {
        "payroll.holidays.colActions",
        "payroll.holidays.colDate",
        "payroll.holidays.colProvince",
        "payroll.holidays.date",
        "payroll.holidays.organisation",
        "payroll.holidays.hiddenItem",
    }, same
