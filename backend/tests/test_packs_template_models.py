"""K-06-T03 — EngagementTemplate (type NTR / Compilation / Review, scope Numo9 / practice, body
with placeholders, version).

Acceptance: a published version is immutable. Also: one owner by a database check (Numo9 without
a practice, a practice version with one), one published version per owner, type and language;
version numbers per owner; a practice draft copies its base; publishing supersedes the previous
published version (the only change allowed on a published version); resolution for an
organisation (a serving practice's published version, else Numo9's); visibility (other practices
never seen); the platform-model allow-list.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.core import checks
from django.db import IntegrityError, transaction

from numo9.packs.template_models import EngagementTemplate, TemplateImmutable, TemplateStatus
from numo9.packs.templates import edit_draft, new_draft, publish, resolve, visible
from numo9.tenancy.models import Organisation, Practice, PracticeAssignment

pytestmark = pytest.mark.django_db
BODY = "To the management of {{ legal_name }}\n\nWe assembled the statements for {{ period_end }}."


def numo9(type: str = "compilation", **fields: Any) -> EngagementTemplate:
    item = EngagementTemplate(type=type, scope="numo9", name=f"Numo9 {type}", body=BODY, **fields)
    item.save()
    return item


@pytest.fixture(autouse=True)
def _no_seeded_wording() -> None:
    """These tests make their own Numo9 versions: the seeded wording (K-06-T04) is set aside."""
    EngagementTemplate.objects.filter(scope="numo9").delete()


@pytest.fixture
def world() -> dict[str, Any]:
    org = Organisation.objects.create(name="Refined Interiors Inc.")
    north = Practice.objects.create(name="North Star CPA")
    other = Practice.objects.create(name="Elsewhere LLP")
    PracticeAssignment.objects.create(practice=north, organisation=org)
    return {"org": org, "north": north, "other": other}


def test_published_is_immutable() -> None:
    item = publish(numo9())
    assert item.status == TemplateStatus.PUBLISHED and item.published_at is not None
    item.body = "Changed"
    with pytest.raises(TemplateImmutable):
        item.save()
    item.refresh_from_db()
    with pytest.raises(TemplateImmutable):
        edit_draft(item, body="Changed")
    with pytest.raises(TemplateImmutable):
        item.delete()
    with pytest.raises(TemplateImmutable):
        publish(item)
    assert EngagementTemplate.objects.get(pk=item.pk).body == BODY


def test_one_owner_check(world: dict[str, Any]) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        EngagementTemplate.objects.create(
            type="review", scope="numo9", practice=world["north"], name="x", body="x"
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        EngagementTemplate.objects.create(type="review", scope="practice", name="x", body="x")
    with pytest.raises(IntegrityError), transaction.atomic():
        EngagementTemplate.objects.create(type="audit", scope="numo9", name="x", body="x")


def test_versions_unique_and_one_published_per_owner() -> None:
    numo9()
    with pytest.raises(IntegrityError), transaction.atomic():
        numo9()  # Numo9 v1 compilation en-ca again (nulls not distinct)
    first = publish(numo9("review"))
    second = EngagementTemplate.objects.create(
        type="review", scope="numo9", name="v2", body=BODY, version=2
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        EngagementTemplate.objects.filter(pk=second.pk).update(status="published")
    publish(second)
    first.refresh_from_db()
    assert (first.status, second.status) == (TemplateStatus.SUPERSEDED, TemplateStatus.PUBLISHED)


def test_practice_draft_copies_its_base_and_numbers_versions(world: dict[str, Any]) -> None:
    base = publish(numo9(review_status="pending_client_review"))
    draft = new_draft(base, world["north"])
    assert (draft.scope, draft.practice, draft.version, draft.body, draft.based_on) == (
        "practice",
        world["north"],
        1,
        BODY,
        base,
    )
    assert draft.review_status == ""
    edit_draft(draft, body=BODY + "\n\nSigned.", name="Our compilation report")
    publish(draft)
    second = new_draft(draft, world["north"])
    assert second.version == 2 and second.body.endswith("Signed.")


def test_resolution_and_visibility(world: dict[str, Any]) -> None:
    org = world["org"]
    assert resolve(org, "compilation") is None
    default = publish(numo9())
    assert resolve(org, "compilation") == default
    theirs = publish(new_draft(default, world["other"]))  # not serving this organisation
    assert resolve(org, "compilation") == default
    ours = new_draft(default, world["north"])
    assert resolve(org, "compilation") == default  # a draft is never used
    publish(ours)
    assert resolve(org, "compilation") == ours
    assert resolve(org, "compilation", "fr-ca") is None
    shown = set(visible(org))
    assert default in shown and ours in shown and theirs not in shown
    PracticeAssignment.objects.filter(practice=world["north"]).update(active=False)
    assert resolve(org, "compilation") == default


def test_platform_model_allow_listed() -> None:
    from numo9.tenancy.checks import PLATFORM_MODELS

    assert "packs.EngagementTemplate" in PLATFORM_MODELS
    assert not [e for e in checks.run_checks() if e.id == "tenancy.E001"]
