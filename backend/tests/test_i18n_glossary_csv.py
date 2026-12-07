"""docs/i18n/glossary_fr-CA.csv — the French (Canada) glossary (X-02-T02).

Acceptance: the CSV validates (≥ 300 terms in every required domain, every Phase 6 §1.4 open
question listed) and converts to the TMS (Weblate) glossary import file.
"""

from __future__ import annotations

import csv
from pathlib import Path

from tools import glossary_csv
from tools.glossary_csv import COLUMNS, OPEN_QUESTIONS, REQUIRED_DOMAINS, Term, load, validate


def test_repository_glossary_is_valid() -> None:
    terms = load()
    assert validate(terms) == []
    assert len(terms) >= 300
    assert {t.domain for t in terms} >= set(REQUIRED_DOMAINS)
    by_en = {t.en_term: t for t in terms}
    for question in OPEN_QUESTIONS:
        assert by_en[question].status in ("open_question", "approved", "rejected")


def test_statutory_terms_use_cra_and_revenu_quebec_wording() -> None:
    by_en = {t.en_term: t.fr_term for t in load()}
    assert by_en["GST/HST"] == "TPS/TVH"
    assert by_en["input tax credit (ITC)"].endswith("(CTI)")
    assert by_en["CCA class"] == "catégorie de DPA"
    assert by_en["undepreciated capital cost (UCC)"].endswith("(FNACC)")
    assert by_en["pay stub"] == "talon de paie"
    assert by_en["credit note"] == "note de crédit"
    assert by_en["email"] == "courriel"


def _term(**overrides: str) -> Term:
    base = {
        "id": "G0001",
        "domain": "tax",
        "en_term": "tax",
        "fr_term": "taxe",
        "definition": "d",
        "source": "CRA RC4022",
        "status": "draft",
        "notes": "",
    }
    base.update(overrides)
    return Term(avoid=(), **base)


def test_validation_reports_each_problem() -> None:
    terms = [
        _term(),
        _term(id="G0001"),  # duplicate id and pair
        _term(id="G0003", en_term="x", fr_term="", status="maybe", domain="space"),
    ]
    errors = "\n".join(validate(terms, min_terms=5))
    assert "duplicate id" in errors
    assert "duplicate EN term" in errors
    assert "fr_term is empty" in errors
    assert "status 'maybe'" in errors
    assert "domain 'space'" in errors
    assert "3 terms; at least 5" in errors
    assert "open question 'organisation'" in errors


def test_header_is_checked(tmp_path: Path) -> None:
    path = tmp_path / "g.csv"
    path.write_text("en,fr\nx,y\n", encoding="utf-8")
    assert glossary_csv.main(["--glossary", str(path)]) == 1


def test_tms_csv_export(tmp_path: Path) -> None:
    out = tmp_path / "tms.csv"
    assert glossary_csv.main(["--tms-csv", str(out)]) == 0
    with out.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert rows and set(rows[0]) == {"source", "target", "explanation"}
    assert {"source": "GST/HST", "target": "TPS/TVH"}.items() <= next(
        r for r in rows if r["source"] == "GST/HST"
    ).items()
    assert len(COLUMNS) == 9
