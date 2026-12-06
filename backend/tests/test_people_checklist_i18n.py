"""M-04-T13 — i18n + a11y (backend part).

Checked: every text of the default checklist templates is a translatable message with a French
translation (the list equals the seed); a checklist created from the defaults shows its items in
French; the accessible texts — the progress sentence of the live region / progress bar and the
task row label with owner, due date, status in words and "required" — in both languages. Every
M-04 backend message has fr-CA (catalogue gate, see the commit). The screens (M-04-T11 / T12)
are not built yet: their axe / keyboard checks come with them.
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.utils import translation

from numo9.people import checklist_copy as copy
from numo9.people import checklists
from numo9.people.checklist_models import ChecklistTemplate
from numo9.people.checklists import load_seed
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db


def seed_texts() -> set[str]:
    texts: set[str] = set()
    for spec in load_seed()["templates"]:
        texts |= {spec["name"], spec.get("description", "")}
        texts |= {t["title"] for t in spec["tasks"]} | {
            t.get("description", "") for t in spec["tasks"]
        }
    return texts - {""}


def test_seeded_texts_are_messages_with_french() -> None:
    assert set(copy.SEED_COPY) == seed_texts()
    with translation.override("fr-ca"):
        assert [t for t in copy.SEED_COPY if copy.localise(t) == t] == []
        assert copy.localise("Standard onboarding") == "Accueil standard"


def test_checklist_items_and_accessible_texts_in_both_languages() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    maya = worker(org)
    with org_context(org):
        checklist = checklists.instantiate(maya, "onboarding", dt.date(2026, 1, 5))
        assert checklist is not None
        td1 = checklists.item_by_code(checklist, "td1")
        with translation.override("en-ca"):
            assert copy.progress_text(7, 10) == "Tasks complete: 7 of 10."
            assert copy.item_label(td1) == (
                "TD1 and provincial TD1 captured — Payroll, due 9 Jan 2026, Open, required"
            )
        with translation.override("fr-ca"):
            rows = copy.localised_items(checklist)
            assert rows[2]["title"] == "TD1 fédéral et provincial saisis"
            assert rows[2]["owner"] == "Paie" and rows[2]["status"] == "Ouvert"
            assert copy.progress_text(7, 10) == "Tâches terminées : 7 sur 10."
            assert rows[2]["label"].startswith(
                "TD1 fédéral et provincial saisis — Paie, échéance le"
            )
            assert rows[2]["label"].endswith(", obligatoire")
            template = ChecklistTemplate.objects.get(code="standard_onboarding")
            assert copy.localise(template.name) == "Accueil standard"
