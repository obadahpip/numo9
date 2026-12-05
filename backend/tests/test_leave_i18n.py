"""M-03-T16 — i18n of Leave: every message en-CA / fr-CA, Canadian terms ("vacation", never
"annual leave"; "vacances", never "congés payés").

Acceptance: the lint passes (glossary / i18n gates). Here: every translatable string of
``numo9/leave`` is in both catalogues with a real (non-empty, non-fuzzy) French translation; no
banned en-CA term (tools/glossary.toml, extended by M-03-T16 with PTO, annual holidays, bank
holiday, PAYE, superannuation) in the English, no France-French leave term in the French; the
leave types and the leave notifications read in French; the whole glossary gate passes.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
from django.utils import translation

from numo9.leave.models import EntryKind, LeaveType
from numo9.leave.routing import APPROVED, REJECTED, SUBMITTED
from numo9.notifications.events import get_event
from numo9.notifications.texts import is_registered, render
from tools import check_glossary
from tools.i18n_catalogs import load_po, parse_po

BACKEND = Path(__file__).resolve().parents[1]
LEAVE = BACKEND / "numo9" / "leave"
PO = {lang: BACKEND / "locale" / lang / "LC_MESSAGES" / "django.po" for lang in ("en_CA", "fr_CA")}
GETTEXT = {"_", "gettext", "gettext_lazy"}
PGETTEXT = {"pgettext", "pgettext_lazy"}
#: France-French or literal terms Canadian payroll French doesn't use for vacation.
FRENCH_BANNED = re.compile(r"cong[ée]s? annuels?|cong[ée]s pay[ée]s", re.IGNORECASE)


def leave_msgids() -> set[str]:
    """Catalogue keys (msgctxt\\x04msgid) of every string marked for translation in the app."""
    keys: set[str] = set()
    for path in LEAVE.rglob("*.py"):
        if "migrations" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
                continue
            args = [
                a.value
                for a in node.args
                if isinstance(a, ast.Constant) and isinstance(a.value, str)
            ]
            if node.func.id in GETTEXT and args:
                keys.add(args[0])
            elif node.func.id in PGETTEXT and len(args) >= 2:
                keys.add(f"{args[0]}\x04{args[1]}")
    return keys


def fuzzy_keys(path: Path) -> set[str]:
    """Keys of the entries flagged fuzzy (a guess msgmerge made, not a translation)."""
    keys: set[str] = set()
    for block in path.read_text(encoding="utf-8").split("\n\n"):
        if re.search(r"^#,.*\bfuzzy\b", block, re.MULTILINE):
            keys.update(entry.key for entry in parse_po(block))
    return keys


def test_the_app_has_its_strings() -> None:
    keys = leave_msgids()
    assert len(keys) > 150
    assert "Vacation" in keys and "leave\x04Expiry" in keys


def test_every_leave_string_is_translated_to_french() -> None:
    keys = leave_msgids()
    english = {e.key for e in load_po(PO["en_CA"])}
    french = {e.key: e for e in load_po(PO["fr_CA"])}
    assert keys - english == set(), "run makemessages"
    assert keys - set(french) == set(), "run makemessages"
    untranslated = sorted(k for k in keys if not french[k].msgstr or not french[k].msgstr[0])
    assert untranslated == []
    assert sorted(keys & fuzzy_keys(PO["fr_CA"])) == []


def test_canadian_terms_in_english_and_french() -> None:
    keys = leave_msgids()
    terms = check_glossary.load_glossary()
    english = {k: k.split("\x04")[-1] for k in keys}
    assert check_glossary.scan(english, terms, "leave") == []
    french = {e.key: e.msgstr[0] for e in load_po(PO["fr_CA"]) if e.key in keys}
    assert [k for k, text in french.items() if FRENCH_BANNED.search(text)] == []


@pytest.mark.gap("gap-31")
@pytest.mark.parametrize(
    "text",
    [
        "Annual leave balance",
        "PTO request",
        "Paid time off",
        "Annual holidays",
        "Bank holiday",
        "PAYE",
        "Superannuation",
    ],
)
def test_non_canadian_leave_and_payroll_terms_fail_the_lint(text: str) -> None:
    assert check_glossary.scan({"k.x": text}, check_glossary.load_glossary(), "t"), text


@pytest.mark.gap("gap-31")
@pytest.mark.parametrize(
    "text",
    [
        "Vacation pay",
        "Statutory holiday pay",
        "Source deductions",
        "Canada Pension Plan (CPP)",
        "Personal leave",
        "Sick leave",
        "Pay by cheque",
    ],
)
def test_canadian_leave_and_payroll_terms_pass(text: str) -> None:
    assert check_glossary.scan({"k.x": text}, check_glossary.load_glossary(), "t") == [], text


def test_leave_types_and_entries_read_in_french() -> None:
    with translation.override("fr-ca"):
        assert str(LeaveType.VACATION.label) == "Vacances"
        assert str(LeaveType.STATUTORY.label) == "Jour férié"
        assert str(EntryKind.CARRY_OVER.label) == "Report"
        assert str(EntryKind.EXPIRY.label) == "Expiration"  # not the stock "Péremption"
    with translation.override("en-ca"):
        assert str(LeaveType.VACATION.label) == "Vacation"


def test_leave_notifications_have_both_languages() -> None:
    params = {
        "employee": "Maya Chen",
        "policy": "Vacances",
        "dates": "2026-07-13",
        "days": "1",
        "note": "",
        "person": "Omar Haddad",
        "reason": "Inventaire",
    }
    for event in (SUBMITTED, APPROVED, REJECTED):
        key = get_event(event).title_key
        assert is_registered(key)
        english, french = render(key, params, "en-ca"), render(key, params, "fr-ca")
        assert english[0] and french[0] and english[0] != french[0], event
        assert english[1] != french[1], event


def test_the_glossary_gate_passes() -> None:
    assert check_glossary.main([]) == 0
