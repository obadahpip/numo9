"""X-02-T34 — French T4 / T4A / T5 cover letters and Summaries (human-readable PDFs) and RL-1
Summary labels; the filed XML is untouched (byte-identical whatever the language)."""

from __future__ import annotations

from typing import Any

import pytest
from django.utils import translation

from numo9.yearend.documents import (
    render_cover_letter_pdf,
    render_rl1_summary_pdf,
    render_summary_pdf,
)
from numo9.yearend.models import SlipType
from numo9.yearend.xmlwriter import build_return
from tests.fr_pdf_helpers import assert_french, matches_fixture, pdf_text
from tests.test_yearend_rl1 import build
from tests.test_yearend_rl1 import ctx as rl1_ctx  # noqa: F401 — fixture
from tests.test_yearend_xml import ctx  # noqa: F401 — fixture

pytestmark = pytest.mark.django_db


def test_french_cover_letter(ctx: dict[str, Any]) -> None:  # noqa: F811
    text = pdf_text(render_cover_letter_pdf(ctx["t4_luc"], language="fr-ca"))
    assert_french(
        text,
        [
            "Votre feuillet T4 de 2026",
            "Vous trouverez ci-joint votre",
            "l’année d’imposition 2026",
            "Case",
            "Nous avons transmis les mêmes renseignements à l’Agence du revenu du Canada.",
            "Conservez cette lettre et le feuillet avec vos documents fiscaux.",
        ],
        ["Your T4 slip", "Enclosed is your", "Keep this letter"],
    )
    matches_fixture("t4_cover_letter.txt", text)


@pytest.mark.parametrize("slip_type", [SlipType.T4, SlipType.T4A, SlipType.T5])
def test_french_summaries(ctx: dict[str, Any], slip_type: str) -> None:  # noqa: F811
    text = pdf_text(render_summary_pdf(ctx["year"], slip_type, "fr-ca"))
    assert_french(
        text,
        [f"Sommaire {slip_type}", "Année d’imposition 2026", "Ligne", "Montant"],
        ["Summary", "Tax year", "Total number"],
    )
    if slip_type == SlipType.T4:
        assert_french(
            text,
            [
                "Nombre total de feuillets T4 produits",
                "Cotisations de l’employeur au RPC",
                "Total des retenues déclarées",
            ],
        )
        matches_fixture("t4_summary.txt", text)


def test_xml_is_byte_identical_whatever_the_language(ctx: dict[str, Any]) -> None:  # noqa: F811
    built = {}
    for language in ("en-ca", "fr-ca"):
        with translation.override(language):
            built[language] = build_return(ctx["year"], SlipType.T4, reference="N9000001").xml
    assert built["en-ca"] == built["fr-ca"]


def test_rl1_summary_prints_french_labels_in_both_locales(rl1_ctx: dict[str, Any]) -> None:  # noqa: F811
    build(rl1_ctx)
    french = pdf_text(render_rl1_summary_pdf(rl1_ctx["org"], 2026, "fr-ca"))
    english = pdf_text(render_rl1_summary_pdf(rl1_ctx["org"], 2026, "en-ca"))
    for text in (french, english):
        assert_french(text, ["Sommaire des relevés 1 (RLZ-1.S)", "Année d’imposition 2026", "Case"])
    assert "A Revenus d'emploi 6 530,00 $" in french and "H Cotisation au RQAP" in french
    assert "(RL-1 Summary)" in english and "(RL-1 Summary)" not in french
    matches_fixture("rl1_summary.txt", french)
