"""scripts/i18n/glossary_lint.py — forbidden terms per locale (X-01-T16).

Acceptance: the lint flags a seeded forbidden term in a fixture.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools import glossary_lint
from tools.glossary_lint import visible_text

PO_HEADER = 'msgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n\n'


def catalogue(path: Path, data: object) -> Path:
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


@pytest.fixture
def french(tmp_path: Path) -> Path:
    catalogue(
        tmp_path / "en-CA.json",
        {
            "tax": {
                "label": "GST/HST",
                "mail": "Email",
                "pay": "Pay by cheque",
                "hint": "To {email}",
            }
        },
    )
    return catalogue(
        tmp_path / "fr-CA.json",
        {
            "tax": {
                "label": "TVA",  # seeded: forbidden
                "mail": "Email",  # still the English placeholder: not a glossary error
                "pay": "Payer par chéque",  # seeded: misspelling
                "hint": "À {email}",  # placeholder name: not scanned
            }
        },
    )


def test_seeded_forbidden_terms_are_flagged(french: Path) -> None:
    problems = glossary_lint.lint("fr-CA", json_files=[french])
    assert problems == [
        "fr-CA fr-CA.json: 'tax.label': banned term 'TVA' (taxe à valeur ajoutée / TVA) — use "
        "TPS/TVH (fédérale) ou TVQ (Québec) [gap-31]",
        "fr-CA fr-CA.json: 'tax.pay': banned term 'chéque' (chèque (misspellings)) — use chèque "
        "[gap-31]",
    ]
    assert glossary_lint.main(["--locale", "fr-CA", "--json", str(french)]) == 1


@pytest.mark.parametrize(
    ("text", "hit"),
    [
        ("Envoyer par e-mail", "e-mail"),
        ("Votre adresse email", "email"),
        ("par courrier électronique", "courrier électronique"),
        ("Solde de congés annuels", "congés annuels"),
        ("taxe sur la valeur ajoutée", "taxe sur la valeur ajoutée"),
        ("Organization", "Organization"),
        ("État/province", "État/province"),
        ("code ZIP", "code ZIP"),
        ("Cheque no 12", "Cheque"),
    ],
)
def test_french_rules(text: str, hit: str) -> None:
    terms = glossary_lint.rules("fr-CA")
    found = [m for term in terms for m in term.matches(visible_text(text))]
    assert found == [hit]


@pytest.mark.parametrize(
    "text",
    [
        "Envoyer par courriel",
        "Payer par chèque",
        "Deux chèques",
        "TPS/TVH et TVQ",
        "Ouvrir Gmail",
        "Montant : {amount, number}",
        "%(email)s a reçu la facture",
        "<a href='mailto:x'>courriel</a>",
        "Indemnité de vacances",
        "Province ou territoire",
    ],
)
def test_correct_french_passes(text: str) -> None:
    terms = glossary_lint.rules("fr-CA")
    assert [m for term in terms for m in term.matches(visible_text(text))] == []


def test_po_and_email_templates_are_scanned(tmp_path: Path) -> None:
    po = tmp_path / "django.po"
    po.write_text(
        PO_HEADER + 'msgid "Email address"\nmsgstr "Adresse e-mail"\n\n'
        'msgid "Total"\nmsgstr "Total"\n',
        encoding="utf-8",
    )
    folder = tmp_path / "email" / "invoice"
    folder.mkdir(parents=True)
    (folder / "body.en-ca.txt").write_text("Your invoice", encoding="utf-8")
    template = folder / "body.fr-ca.txt"
    template.write_text("{% load i18n %}Votre facture TVA incluse {{ number }}", encoding="utf-8")
    problems = glossary_lint.lint("fr-CA", po_files=[po], templates=[template])
    assert [p.split(": banned term ")[1].split(" (")[0] for p in problems] == [
        "'e-mail'",
        "'TVA'",
    ]


def test_english_uses_the_existing_glossary(tmp_path: Path) -> None:
    english = catalogue(
        tmp_path / "en-CA.json", {"a": {"b": "Annual leave balance", "c": "Pay by Check"}}
    )
    problems = glossary_lint.lint("en-CA", json_files=[english])
    assert len(problems) == 3 and "annual leave" in problems[0].lower()  # + Check, pay by check


def test_committed_catalogues_pass() -> None:
    assert glossary_lint.main([]) == 0
