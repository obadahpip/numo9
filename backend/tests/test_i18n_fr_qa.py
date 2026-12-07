"""X-02-T47 — French catalogue QA (backend/tools/fr_qa.py): typography and consistency.

Checked: each typography rule finds and fixes its case without touching placeholders, URLs,
times or ICU syntax (an apostrophe before {name} becomes ’, so ICU no longer quotes the
brace). The .po fixer edits msgstr lines in place and never the header or a msgid. The
committed catalogues and French email templates have no typography error left. The
consistency warnings are limited to reviewed variants.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tools import fr_qa

NB = " "


@pytest.mark.parametrize(
    ("text", "fixed", "rule"),
    [
        ("Montant dû : {amount}", f"Montant dû{NB}: {{amount}}", "colon"),
        ("Total :\\n%(total)s", f"Total{NB}:\\n%(total)s", "colon"),
        ("Courriel: ", f"Courriel{NB}: ", "colon"),
        ("« {name} »", f"«{NB}{{name}}{NB}»", "guillemets"),
        ("13 % et 1 234,56 $", f"13{NB}% et 1 234,56{NB}$", "number_unit"),
        ("{rate, number} %", f"{{rate, number}}{NB}%", "number_unit"),
        ("l'organisation", "l’organisation", "apostrophe"),
        ("d'{name}", "d’{name}", "apostrophe"),
        (
            "{n, plural, one {# fichier d'origine} other {#}}",
            "{n, plural, one {# fichier d’origine} other {#}}",
            "apostrophe",
        ),
        ("Des questions ?", "Des questions?", "space_before"),
    ],
)
def test_rules(text: str, fixed: str, rule: str) -> None:
    assert rule in fr_qa.problems_of(text)
    assert fr_qa.fix(text) == fixed
    assert fr_qa.problems_of(fixed) == []


@pytest.mark.parametrize(
    "text",
    [
        "Voir https://app.numo9.ca/a:b?x=1",
        "%(hours)s:%(minutes)s",
        "Heure 12:30",
        "'{'littéral'}'",
        "Ctrl+K",
        f"Déjà correct{NB}: oui",
    ],
)
def test_left_alone(text: str) -> None:
    assert fr_qa.fix(text) == text


def test_po_fixer_edits_msgstr_lines_only(tmp_path: Path) -> None:
    po = tmp_path / "django.po"
    po.write_text(
        'msgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n\n'
        'msgid "Total:"\nmsgstr "Total :"\n\n'
        '#, python-format\nmsgid "Hello"\nmsgstr ""\n"Bonjour l\'ami :\\n"\n"%(name)s"\n',
        encoding="utf-8",
    )
    assert fr_qa.fix_po(po) == 2
    text = po.read_text(encoding="utf-8")
    assert '"Content-Type: text/plain; charset=UTF-8\\n"' in text
    assert 'msgid "Total:"' in text and f'msgstr "Total{NB}:"' in text
    assert f'"Bonjour l’ami{NB}:\\n"' in text


def test_committed_catalogues_are_clean() -> None:
    found = fr_qa.report()
    errors = found["errors"]
    assert isinstance(errors, list)
    assert not errors, errors[:10]
    warnings = found["warnings"]
    assert isinstance(warnings, list)
    # Reviewed: "Échéance" is the short column/section label of "Due date".
    assert {w["en"] for w in warnings} <= {"Due date"}, warnings
