"""M-05-T02 — ``LetterTemplate`` (type, language, body with merge tags, version) + 5 seeded
English built-ins with French keys.

Acceptance: seeded. Also: CRUD with audit, version bump on a changed subject or body only, unique
key per organisation and language, validation codes, restore of a built-in, translated names,
organisation scoping and row-level security.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.db import connection
from django.utils import translation

from numo9.audit.models import AuditEvent
from numo9.hrdocs.models import HrDocsError, LetterTemplate, LetterType
from numo9.hrdocs.seed import BUILTIN_NAMES, ensure_builtin_templates, load_seed, restore_builtin
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def code(error: HrDocsError) -> str:
    return str(next(iter(error.error_dict.values()))[0].code)


def make(org: Organisation, **fields: Any) -> LetterTemplate:
    values: dict[str, Any] = {
        "name": "Remote work agreement",
        "letter_type": LetterType.OTHER,
        "subject": "Remote work",
        "body": "Dear {{ worker.first_name }},\n\nYou may work from home.",
        **fields,
    }
    with org_context(org):
        template = LetterTemplate(organisation=org, **values)
        template.save()
        return template


def test_five_english_builtins_are_seeded_with_french_slots(org: Organisation) -> None:
    assert ensure_builtin_templates(org) == 10  # 5 English + their 5 French slots (M-05-T11)
    assert ensure_builtin_templates(org) == 0  # idempotent
    with org_context(org):
        rows = list(LetterTemplate.objects.filter(language="en-ca").order_by("key"))
        slots = list(LetterTemplate.objects.filter(language="fr-ca").order_by("key"))
    assert [r.key for r in rows] == [
        "employment_confirmation",
        "employment_offer",
        "reference",
        "salary_change",
        "termination",
    ]
    assert {r.letter_type for r in rows} == set(LetterType.values) - {"other"}
    for row in rows:
        assert row.is_builtin and row.language == "en-ca" and row.version == 1
        assert row.i18n_key == f"hrdocs.template.{row.key}"
        assert "{{ " in row.body and row.subject
    assert len(load_seed()["templates"]) == 5
    assert [(s.key, s.i18n_key, s.is_builtin, s.body, s.subject) for s in slots] == [
        (r.key, r.i18n_key, True, "", "") for r in rows
    ]
    assert {s.name for s in slots} == {
        "Offre d’emploi",
        "Attestation d’emploi",
        "Changement de salaire",
        "Fin d’emploi",
        "Lettre de recommandation",
    }
    with translation.override("fr-ca"):
        assert str(BUILTIN_NAMES["employment_offer"]) == "Offre d’emploi"
    other = Organisation.objects.create(name="Other Co.")
    assert ensure_builtin_templates(other) == 10  # per organisation


def test_crud_and_versions(org: Organisation) -> None:
    template = make(org)
    assert template.key == "remote_work_agreement" and template.version == 1
    with org_context(org):
        template.name = "Remote work"
        template.save()
        assert template.version == 1  # the name isn't the letter
        template.body = template.body + "\n\nThanks."
        template.save()
        assert template.version == 2
        template.subject = "Remote work arrangement"
        template.save()
        template.refresh_from_db()
        assert template.version == 3
        template.soft_delete()
        assert LetterTemplate.objects.filter(deleted_at__isnull=True).count() == 0
    make(org, name="Remote work agreement")  # the key is free once deleted
    actions = list(
        AuditEvent.objects.unscoped(reason="test")
        .filter(object_type="hrdocs.LetterTemplate", object_id=str(template.public_id))
        .values_list("action", flat=True)
        .order_by("id")
    )
    assert actions[0] == "hrdocs.lettertemplate.created"
    assert actions[-1] == "hrdocs.lettertemplate.deleted"


def test_the_same_key_in_two_languages(org: Organisation) -> None:
    make(org, key="remote", language="en-ca")
    french = make(org, key="remote", language="fr-ca", name="Télétravail")
    assert french.language == "fr-ca"
    with pytest.raises(HrDocsError) as error:
        make(org, key="remote", language="fr-ca", name="Autre")
    assert code(error.value) == "hrdocs.template.name_taken"


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"name": "  "}, "hrdocs.template.name"),
        ({"letter_type": "memo"}, "hrdocs.template.type"),
        ({"language": "es"}, "hrdocs.template.language"),
        ({"body": "x" * 20_001}, "hrdocs.template.too_long"),
    ],
)
def test_validation(org: Organisation, fields: dict[str, Any], expected: str) -> None:
    with pytest.raises(HrDocsError) as error:
        make(org, **fields)
    assert code(error.value) == expected


def test_restore_builtin(org: Organisation) -> None:
    ensure_builtin_templates(org)
    with org_context(org):
        offer = LetterTemplate.objects.get(key="employment_offer", language="en-ca")
        original = offer.body
        offer.body = "Changed."
        offer.save()
        restored = restore_builtin(offer)
    assert restored.body == original and restored.version == 3
    custom = make(org)
    with pytest.raises(ValueError):
        restore_builtin(custom)


def test_scoping_and_row_level_security(org: Organisation) -> None:
    make(org)
    other = Organisation.objects.create(name="Other Co.")
    with org_context(other):
        assert LetterTemplate.objects.count() == 0
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class "
            "WHERE relname = 'hrdocs_lettertemplate'"
        )
        assert cursor.fetchone() == (True, True)
