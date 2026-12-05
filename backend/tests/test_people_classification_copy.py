"""N-11-T11 — disclaimer and guidance copy (EN, FR keys).

Acceptance (copy approved — review by the project lead): the copy exists in en-CA and fr-CA and is
what the screens and API will show. Checked here: the disclaimer says software, not legal or tax
advice, and who decides officially (CRA CPT1 / Revenu Québec); the plan's contractor-treatment
microcopy word for word; every text of the seeded factor set is a translatable message (the list
equals the seed) and has a French translation; the guidance block, the localised questionnaire
(Québec notes only for QC workers) and the "why" list in French.
"""

from __future__ import annotations

import json

import pytest
from django.utils import translation

from numo9.people import classification_copy as copy
from numo9.people.classification_engine import rationale_json, suggest
from numo9.people.classification_models import ClassificationFactorSet
from numo9.people.classification_seed import load_seed
from tests.test_people_classification_engine import SCENARIOS

pytestmark = pytest.mark.django_db
#: Words spelled the same in both languages.
SAME_IN_FRENCH = {"Intention"}


def seed_texts() -> set[str]:
    texts: set[str] = set()
    for spec in load_seed()["sets"]:
        texts |= {spec["name"], spec["quebec_note"]}
        for factor in spec["factors"]:
            texts |= {factor["title"], factor["guidance"], factor["quebec_note"]}
            for q in factor["questions"]:
                texts |= {q["text"], q["help"], q["yes_rationale"], q["no_rationale"]}
    return texts - {""}


def cra() -> ClassificationFactorSet:
    return ClassificationFactorSet.objects.get(code="cra", version=1)


def test_disclaimer_and_microcopy_in_english() -> None:
    with translation.override("en-ca"):
        assert "not legal or tax advice" in str(copy.DISCLAIMER_SHORT)
        assert "CPT1" in str(copy.DISCLAIMER) and "Revenu Québec" in str(copy.DISCLAIMER)
        assert "it suggests, you decide" in str(copy.DISCLAIMER)
        assert str(copy.TREATMENT_COPY["contractor"]) == (
            "Contractor treatment selected: no CPP, EI or income tax will be withheld, and "
            "payments will appear on a T4A."
        )
        assert set(copy.OUTCOME_HELP) == {"employee_leaning", "contractor_leaning", "inconclusive"}


def test_every_seeded_text_is_a_message_with_a_french_translation() -> None:
    assert set(copy.SEED_COPY) == seed_texts()
    with translation.override("fr-ca"):
        missing = [t for t in copy.SEED_COPY if copy.localise(t) == t and t not in SAME_IN_FRENCH]
        assert missing == []
        for text in (
            copy.DISCLAIMER,
            copy.DISCLAIMER_SHORT,
            copy.SUGGESTION_NOT_DECISION,
            copy.INCOMPLETE,
            copy.YTD_KEPT,
            copy.REASSESS,
            copy.EVIDENCE_HELP,
            *copy.OUTCOME_HELP.values(),
            *copy.TREATMENT_COPY.values(),
        ):
            with translation.override("en-ca"):
                english = str(text)
            assert str(text) != english
        assert "conseil juridique ou fiscal" in str(copy.DISCLAIMER_SHORT)
        assert "T4A" in str(copy.TREATMENT_COPY["contractor"])


def test_guidance_block_and_questionnaire_in_french() -> None:
    with translation.override("fr-ca"):
        block = copy.guidance(quebec=True, factor_set=cra())
        assert block["quebec"].startswith("Québec : Revenu Québec tranche selon le Code civil")
        assert copy.guidance()["quebec"] == ""
        assert block["treatments"]["contractor"].startswith("Traitement d’entrepreneur choisi")
        questionnaire = copy.factor_set_copy(cra(), quebec=False)
        assert questionnaire["name"] == "Facteurs de l’ARC — employé ou travailleur autonome"
        assert [f["title"] for f in questionnaire["factors"]][:3] == [
            "Intention",
            "Contrôle",
            "Outils et équipement",
        ]
        assert sum(len(f["questions"]) for f in questionnaire["factors"]) == 19
        assert all(f["quebec_note"] == "" for f in questionnaire["factors"])
        quebec = copy.factor_set_copy(cra(), quebec=True)
        assert "lien de subordination" in quebec["factors"][1]["quebec_note"]


def test_why_list_in_both_languages() -> None:
    incomplete = next(s for s in SCENARIOS if s["name"].startswith("incomplete"))
    items = json.loads(json.dumps(rationale_json(suggest(cra(), incomplete["answers"]))))
    with translation.override("en-ca"):
        lines = copy.rationale_lines(items)
        assert lines[0] == "A written agreement says the worker is self-employed. (Intention)"
        assert lines[-1] == "No answer yet for Integration."
        assert any(line.startswith("Not sure: Do both parties act") for line in lines)
    with translation.override("fr-ca"):
        lines = copy.rationale_lines(items)
        assert lines[0] == "Une entente écrite indique que le travailleur est autonome. (Intention)"
        assert lines[-1] == "Aucune réponse pour l’instant pour Intégration."
        assert any(line.startswith("Pas certain : Les deux parties agissent") for line in lines)
