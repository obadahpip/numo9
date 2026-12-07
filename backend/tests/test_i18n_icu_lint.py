"""ICU validity and placeholder parity lint (X-01-T15, ADR-0021).

Acceptance: invalid plural syntax fails with file and line.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools import check_icu
from tools.check_icu import IcuError, icu_arguments


def write(path: Path, data: object) -> Path:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def test_invalid_plural_fails_with_file_and_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    catalogue = write(
        tmp_path / "fr-CA.json",
        {
            "sales": {
                "title": "Ventes",
                "overdue": "{count, plural, one {# facture en retard}}",
            }
        },
    )
    assert check_icu.main(["--json", str(catalogue)]) == 1
    err = capsys.readouterr().err
    assert f"{catalogue.as_posix()}:4: sales.overdue: invalid ICU message" in err
    assert "plural needs an 'other' case" in err


@pytest.mark.parametrize(
    ("message", "names"),
    [
        ("Hello", set()),
        ("Invoice {number} for {amount}", {"number", "amount"}),
        ("{count, plural, one {# invoice} other {# invoices}}", {"count"}),
        ("{count, plural, =0 {none} one {# item} other {# items}}", {"count"}),
        ("{n, selectordinal, one {#st} two {#nd} few {#rd} other {#th}}", {"n"}),
        (
            "{kind, select, bill {Bill} invoice {Invoice {number}} other {Document}}",
            {"kind", "number"},
        ),
        ("{rate, number, percent}", {"rate"}),
        ("{due, date, long} at {due, time, short}", {"due"}),
        ("It''s '{'literal'}' text", set()),
        ("L’ARC n’a pas répondu", set()),
    ],
)
def test_valid_messages(message: str, names: set[str]) -> None:
    assert icu_arguments(message) == names


@pytest.mark.parametrize(
    ("message", "problem"),
    [
        ("Invoice {number", "expected ',' or '}' after 'number'"),
        ("Invoice number}", "unmatched '}'"),
        ("{count, plural, one {# item}}", "needs an 'other' case"),
        ("{count, plural, single {# item} other {# items}}", "bad plural key 'single'"),
        ("{count, plural, one {#} one {#} other {#}}", "twice"),
        ("{kind, select, other}", "needs a message in braces"),
        ("{amount, money}", "unknown argument type 'money'"),
        ("{bad name}", "bad argument name"),
    ],
)
def test_invalid_messages(message: str, problem: str) -> None:
    with pytest.raises(IcuError, match=problem.replace("(", r"\(")):
        icu_arguments(message)


def test_french_must_keep_the_english_arguments(tmp_path: Path) -> None:
    english = {"pay": {"due": "Pay {amount} by {date}", "count": "{n} invoices"}}
    french = write(
        tmp_path / "fr-CA.json",
        {"pay": {"due": "Payez {montant} d’ici le {date}", "count": "{n} factures"}},
    )
    errors = check_icu.check_json(french, check_icu._flatten(english))
    assert errors == [
        f"{french.as_posix()}:3: pay.due: arguments differ from en-CA — missing {{amount}}; "
        "unknown {montant}"
    ]


def test_po_placeholders_must_match_the_msgid(tmp_path: Path) -> None:
    po = tmp_path / "django.po"
    po.write_text(
        'msgid ""\nmsgstr ""\n\n'
        '#, python-format\nmsgid "Invoice %(number)s"\nmsgstr "Facture %(numero)s"\n\n'
        '#, python-format\nmsgid "%(n)s day"\nmsgid_plural "%(n)s days"\n'
        'msgstr[0] "un jour"\nmsgstr[1] "%(n)s jours"\n\n'
        '#, python-format\nmsgid "Rate %(rate)s"\nmsgstr "Taux % %(rate)s"\n\n'
        '#, fuzzy, python-format\nmsgid "Due %(date)s"\nmsgstr "Montant"\n\n'
        'msgid "% of revenue"\nmsgstr "% des produits"\n\n'
        'msgid "The file is not ready."\nmsgstr "%(name)s est vide."\n',
        encoding="utf-8",
    )
    errors = check_icu.check_po(po)
    rel = po.as_posix()
    assert errors == [
        f"{rel}:6: 'Invoice %(number)s': msgstr uses %(numero)s not in the msgid",
        f"{rel}:6: 'Invoice %(number)s': msgstr drops %(number)s",
        f"{rel}:16: 'Rate %(rate)s': malformed % directive '% %'",
        f"{rel}:26: 'The file is not ready.': msgstr uses %(name)s not in the msgid",
    ]  # the singular "un jour" may drop %(n)s; fuzzy and literal-% labels are skipped


def test_committed_catalogues_pass() -> None:
    assert check_icu.main([]) == 0
