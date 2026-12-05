"""Engagement templates — draft, edit, publish and resolution (K-06-T03).

- ``new_draft(base, practice, user)`` — the practice's next draft of ``base``'s type and language
  (version = the practice's highest + 1), its text copied from ``base`` (Numo9's wording or one of
  the practice's versions), ``based_on`` = ``base``;
- ``edit_draft(template, name=…, body=…)`` — only a draft (``TemplateImmutable`` otherwise);
- ``publish(template, user)`` — only a draft; in one transaction the owner's published version of
  the same type and language becomes *Superseded*, then this one *Published* (immutable). The
  placeholders are checked first (K-06-T05: an unknown placeholder refuses publishing);
- ``resolve(organisation, type, language)`` — the version a pack uses for an organisation: the
  published version of a practice serving it (oldest assignment first), else Numo9's published
  wording (``None`` when neither exists);
- ``visible(organisation)`` — Numo9's versions and those of the practices serving the
  organisation (what the API lists; nothing else is ever reachable).
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.db.models import Max, Q, QuerySet
from django.utils import timezone

from numo9.tenancy.models import Organisation, Practice

from .template_models import (
    EngagementTemplate,
    TemplateImmutable,
    TemplateScope,
    TemplateStatus,
)


def serving_practices(organisation: Organisation) -> list[Practice]:
    """Practices actively assigned to the organisation, oldest assignment first."""
    from numo9.tenancy.models import PracticeAssignment

    return [
        row.practice
        for row in PracticeAssignment.objects.filter(organisation=organisation, active=True)
        .select_related("practice")
        .order_by("created_at", "pk")
    ]


def visible(organisation: Organisation) -> QuerySet[EngagementTemplate]:
    practices = [p.pk for p in serving_practices(organisation)]
    return EngagementTemplate.objects.filter(
        Q(scope=TemplateScope.NUMO9) | Q(practice_id__in=practices)
    ).select_related("practice", "based_on")


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def new_draft(base: EngagementTemplate, practice: Practice, user: Any = None) -> EngagementTemplate:
    with transaction.atomic():
        Practice.objects.select_for_update().filter(pk=practice.pk).first()
        top = EngagementTemplate.objects.filter(
            scope=TemplateScope.PRACTICE,
            practice=practice,
            type=base.type,
            language=base.language,
        ).aggregate(top=Max("version"))["top"]
        draft = EngagementTemplate(
            type=base.type,
            scope=TemplateScope.PRACTICE,
            practice=practice,
            language=base.language,
            version=int(top or 0) + 1,
            name=base.name,
            body=base.body,
            based_on=base,
            created_by=_person(user),
        )
        draft.save()
        return draft


def edit_draft(
    template: EngagementTemplate, *, name: str | None = None, body: str | None = None
) -> EngagementTemplate:
    if template.status != TemplateStatus.DRAFT:
        raise TemplateImmutable()
    if name is not None:
        template.name = name
    if body is not None:
        template.body = body
    template.save()
    return template


def publish(template: EngagementTemplate, user: Any = None) -> EngagementTemplate:
    from .placeholders import assert_publishable

    if template.status != TemplateStatus.DRAFT:
        raise TemplateImmutable()
    assert_publishable(template.body)
    with transaction.atomic():
        current = (
            EngagementTemplate.objects.select_for_update()
            .filter(
                scope=template.scope,
                practice=template.practice,
                type=template.type,
                language=template.language,
                status=TemplateStatus.PUBLISHED,
            )
            .first()
        )
        if current is not None:
            current.status = TemplateStatus.SUPERSEDED
            current.save()
        template.status = TemplateStatus.PUBLISHED
        template.published_at = timezone.now()
        template.published_by = _person(user)
        template.save()
        return template


def resolve(
    organisation: Organisation, type: str, language: str = "en-ca"
) -> EngagementTemplate | None:
    published = EngagementTemplate.objects.filter(
        type=type, language=language, status=TemplateStatus.PUBLISHED
    )
    for practice in serving_practices(organisation):
        found = published.filter(scope=TemplateScope.PRACTICE, practice=practice).first()
        if found is not None:
            return found
    numo9: EngagementTemplate | None = published.filter(scope=TemplateScope.NUMO9).first()
    return numo9
