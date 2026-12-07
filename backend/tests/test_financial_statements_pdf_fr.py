"""X-02-T38 — French financial statements, two-book side by side, management pack and adviser
templates.

Checked:

- The income statement, balance sheet and statement of retained earnings print in French: titles,
  section and total labels, period and column dates (« 31 déc. 2026 ») and fr-CA amounts.
- The two-book side-by-side view (K-07-T14) labels its columns « Comptable · Ajustements ·
  Fiscal ». The tax statements (K-08) use the same labels. Amounts are identical in both
  languages.
- A French management pack prints its contents and the French engagement wording.
- The French adviser templates (« Rapport de mission de compilation » NCSC 4200, « Avis au
  lecteur », « Rapport de mission d’examen » NCME 2400) use the same placeholders as the English
  ones and avoid the published illustrative phrasings.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

import pytest
from django.utils import translation

from numo9.corptax.provision import confirm
from numo9.corptax.versions import compute
from numo9.packs.rendering import render_pack_pdf
from numo9.packs.sections import SectionContext
from numo9.packs.sections import registry as sections
from numo9.packs.wording import NUMO9_V1
from numo9.packs.wording_fr import NUMO9_V1_FR
from numo9.reports.engine import registry
from numo9.reports.exports import render_pdf
from numo9.reports.runner import report_body
from numo9.tenancy.context import org_context
from tests.corptax_compliance import build as build_corporation
from tests.corptax_compliance import load_cases
from tests.fr_pdf_helpers import assert_french, matches_fixture, pdf_text
from tests.pack_helpers import YEAR, set_legal_name
from tests.report_helpers import report_books

pytestmark = pytest.mark.django_db
TODAY = dt.date(2027, 1, 5)
PERIOD = {"date_from": "2026-01-01", "date_to": "2026-12-31"}
SIDE = ["Comptable", "Ajustements", "Fiscal"]


def render(org: Any, report_id: str, params: dict[str, Any], language: str) -> str:
    with translation.override(language):
        body = report_body(org, registry.get(report_id), params, today=TODAY)
    return pdf_text(render_pdf(body, language))


@pytest.fixture
def books() -> Any:
    return report_books()["org"]


def test_french_income_statement_side_by_side(books: Any) -> None:
    text = render(books, "profit_and_loss", {**PERIOD, "book": "side_by_side"}, "fr-ca")
    assert_french(
        text,
        [
            "État des résultats",
            "du 1 janv. 2026 au 31 déc. 2026",
            "Livres comptable et fiscal, côte à côte",
            *SIDE,
            "Produits",
            "Charges d’exploitation",
            "Impôts sur le revenu",
            "Résultat net 3 650,00 $ 0,00 $ 3 650,00 $",
        ],
        ["Income taxes", "Net income", "Accounting", "Adjustments", "DEC"],
    )
    matches_fixture("profit_and_loss_side_by_side.txt", text)


def test_french_balance_sheet_side_by_side(books: Any) -> None:
    text = render(books, "balance_sheet", {"as_of": "2026-12-31", "book": "side_by_side"}, "fr-ca")
    assert_french(
        text,
        [
            "Bilan",
            "Au 31 déc. 2026",
            *SIDE,
            "Actif à court terme",
            "Bénéfice de l’exercice 3 650,00 $",
            "Total du passif et des capitaux",
        ],
        ["Current year earnings", "DEC"],
    )
    matches_fixture("balance_sheet_side_by_side.txt", text)


def test_french_statement_of_retained_earnings(books: Any) -> None:
    text = render(books, "retained_earnings", PERIOD, "fr-ca")
    assert_french(
        text,
        [
            "État des bénéfices non répartis",
            "Bénéfices non répartis au début de la période",
            "Dividendes 0,00 $",
            "Bénéfices non répartis à la fin de la période 3 650,00 $",
        ],
        ["Statement of retained earnings", "Dividends"],
    )


def test_side_by_side_amounts_are_the_same_in_both_languages(books: Any) -> None:
    params = {**PERIOD, "book": "side_by_side"}
    english = render(books, "profit_and_loss", params, "en-ca")
    french = render(books, "profit_and_loss", params, "fr-ca")
    assert "accounting" in english.casefold()  # English labels unchanged

    def amounts(text: str, french: bool) -> list[str]:
        found = re.findall(r"-?[\d  ,.]+\$" if french else r"\$-?[\d,]+\.\d\d", text)
        return [re.sub(r"[^\d-]", "", a) for a in found]

    assert amounts(english, False) == amounts(french, True)


@pytest.mark.parametrize("report_id", ["tax_income_statement", "tax_balance_sheet"])
def test_french_tax_statements_side_by_side(report_id: str) -> None:
    case = next(c for c in load_cases() if c["name"] == "ccpc_on_basic")
    corporation = build_corporation(case)
    compute(corporation, 2026)
    confirm(corporation, 2026, number=1, attested=True)
    text = render(corporation, report_id, {"tax_year": 2026, "view": "side_by_side"}, "fr-ca")
    title = "État des résultats aux fins de l’impôt"
    if report_id == "tax_balance_sheet":
        title = "Bilan aux fins de l’impôt"
    assert_french(text, [title, *SIDE], ["Accounting", "Adjustments"])
    assert "TAXES" not in text  # the tax book, not sales taxes


def test_french_management_pack() -> None:
    org = report_books()["org"]
    set_legal_name(org)
    with org_context(org), translation.override("fr-ca"):
        letter = sections.get("engagement_report")
        report = sections.get("report")
        parts = [
            letter.render(
                SectionContext(
                    org, YEAR, letter.clean_options({"type": "compilation"}), language="fr-ca"
                )
            ).as_dict(),
            report.render(
                SectionContext(
                    org,
                    YEAR,
                    report.clean_options({"report": "profit_and_loss"}),
                    language="fr-ca",
                )
            ).as_dict(),
        ]
    title = "Dossier de fin d’exercice 2026"
    content: dict[str, Any] = {
        "language": "fr-ca",
        "cover": {
            "title": title,
            "subtitle": "Pour le conseil d’administration",
            "legal_name": "Refined Interiors Inc.",
            "display_name": "Refined Interiors",
            "period_label": "du 1er janvier 2026 au 31 décembre 2026",
            "book_label": "Livre comptable",
            "practice_name": "",
        },
        "sections": [{"id": str(i), **part} for i, part in enumerate(parts)],
    }
    options = {"cover": True, "contents": True, "title": title}
    text = pdf_text(render_pack_pdf(content, options, draft=True, language="fr-ca"))
    assert_french(
        text,
        [
            "Table des matières",
            "Rapport de mission de compilation",
            "Norme canadienne de services connexes (NCSC) 4200",
            "du 1er janvier 2026 au 31 décembre 2026",
            "État des résultats",
            "Résultat net",
        ],
        ["Contents", "Compilation engagement report", "Net income"],
    )


#: Phrasings of the French edition of published illustrative reports that Numo9's French wording
#: must not reuse (a guard, not a proof: the texts were written for Numo9).
FORBIDDEN_FR = (
    "sur la base des informations fournies par la direction, nous avons compilé",
    "le lecteur doit garder à l’esprit",
    "le lecteur doit garder à l'esprit",
    "rien n’a été porté à notre attention",
    "rien n'a été porté à notre attention",
    "il n’a rien été porté à notre attention",
    "nous avons effectué l’examen des états financiers ci-joints",
    "la direction est responsable de l’information financière ci-jointe",
)


@pytest.mark.parametrize(
    ("english", "french"),
    list(zip(NUMO9_V1, NUMO9_V1_FR, strict=True)),
    ids=[kind for kind, _n, _b in NUMO9_V1],
)
def test_french_adviser_templates(
    english: tuple[str, str, str], french: tuple[str, str, str]
) -> None:
    kind, _name, body = french
    assert kind == english[0]
    placeholders = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")
    assert set(placeholders.findall(body)) == set(placeholders.findall(english[2]))
    assert body.count("## ") == english[2].count("## ")  # same headings
    flat = " ".join(body.lower().split())
    assert not [phrase for phrase in FORBIDDEN_FR if phrase in flat]
    assert {"compilation": "NCSC) 4200", "ntr": "Avis au lecteur", "review": "NCME 2400"}[
        kind
    ] in body
    assert "'" not in body  # typographic apostrophes only
    assert not re.search("[^\u00a0]:", body), "no-break space before a colon (house rule)"
