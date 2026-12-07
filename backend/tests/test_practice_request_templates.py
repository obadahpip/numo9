"""O-03-T04 — the four original document request templates (Year-end, GST/HST quarter, Payroll
onboarding, New client), English and French.

Acceptance: seeding is idempotent. Also: each item keeps both labels; the template's name follows
the language asked; a deleted original is not brought back; another practice gets its own.
"""

from __future__ import annotations

import pytest

from numo9.practice.models import DocumentRequestTemplate, DocumentRequestTemplateItem
from numo9.practice.request_templates import ORIGINALS, seed_templates
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db


def test_seed_is_idempotent_and_bilingual() -> None:
    w = EngagementWorld()
    created = seed_templates(w.firm, user=w.admin_user)
    assert [t.seed_key for t in created] == [
        "year_end",
        "gst_hst_quarter",
        "payroll_onboarding",
        "new_client",
    ]
    assert [t.name for t in created] == [
        "Year-end",
        "GST/HST quarter",
        "Payroll onboarding",
        "New client",
    ]
    assert seed_templates(w.firm) == []  # nothing the second time
    templates = DocumentRequestTemplate._base_manager.filter(practice=w.firm)
    assert templates.count() == 4
    items = DocumentRequestTemplateItem._base_manager.filter(practice=w.firm)
    assert items.count() == sum(len(o.items) for o in ORIGINALS) == 21
    assert all(i.label and i.label_fr and i.label != i.label_fr for i in items)
    t4 = items.get(label="Federal and provincial TD1 forms for each employee")
    assert t4.label_fr == "Formulaires TD1 fédéral et provincial pour chaque employé"
    assert t4.required and t4.due_offset_days == 3 and t4.position == 2
    optional = items.filter(template__seed_key="year_end", required=False).count()
    assert optional == 3


def test_deleted_original_stays_deleted_and_language() -> None:
    w = EngagementWorld()
    seed_templates(w.firm)
    gst = DocumentRequestTemplate._base_manager.get(practice=w.firm, seed_key="gst_hst_quarter")
    gst.soft_delete()
    assert seed_templates(w.firm) == []
    from tests.workspace_helpers import practice, user

    other = practice("Rival LLP", user("boss@rival.ca"))
    french = seed_templates(other, language="fr-ca")
    assert [t.name for t in french][:2] == ["Fin d’exercice", "Trimestre de TPS/TVH"]
