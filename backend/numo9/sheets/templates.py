"""Sheet template service (L-03): versions, publishing and what an organisation may use.

- ``new_version(template, content, user)`` — a draft version numbered after the last one;
- ``publish(version, user)`` — Draft → Published (then immutable, ``TemplateVersion``);
- ``serving_practices(organisation)`` / ``available_templates(organisation)`` — the built-in
  templates, those of the practices actively serving the organisation and the organisation's own,
  each with its latest published version (templates without one are left out).
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.db.models import Max, Q, QuerySet
from django.utils import timezone

from .template_models import (
    SheetTemplate,
    TemplateScope,
    TemplateVersion,
    TemplateVersionImmutable,
    TemplateVersionStatus,
)


def new_version(
    template: SheetTemplate, content: dict[str, Any], user: Any = None, notes: str = ""
) -> TemplateVersion:
    """A draft version after the template's last one."""
    with transaction.atomic():
        SheetTemplate.objects.select_for_update().filter(pk=template.pk).first()
        last = template.versions.aggregate(n=Max("number"))["n"] or 0
        version = TemplateVersion(
            template=template, number=last + 1, content=content, notes=notes, created_by=user
        )
        version.save()
    return version


def publish(version: TemplateVersion, user: Any = None) -> TemplateVersion:
    """Publish a draft; a published version can't be published (or changed) again."""
    if version.is_published:
        raise TemplateVersionImmutable()
    version.status = TemplateVersionStatus.PUBLISHED
    version.published_at = timezone.now()
    version.published_by = user
    version.save()
    return version


def serving_practices(organisation: Any) -> list[Any]:
    """Practices actively assigned to the organisation (their templates reach it)."""
    from numo9.tenancy.models import PracticeAssignment

    return [
        a.practice
        for a in PracticeAssignment.objects.filter(organisation=organisation, active=True)
        .select_related("practice")
        .order_by("created_at", "pk")
    ]


def visible_templates(organisation: Any) -> QuerySet[SheetTemplate]:
    """Every live template the organisation may use (built-in, its practices', its own)."""
    practices = [p.pk for p in serving_practices(organisation)]
    return SheetTemplate.objects.filter(archived_at__isnull=True).filter(
        Q(scope=TemplateScope.BUILTIN)
        | Q(scope=TemplateScope.PRACTICE, practice_id__in=practices)
        | Q(scope=TemplateScope.ORGANISATION, organisation=organisation)
    )


def available_templates(organisation: Any) -> list[tuple[SheetTemplate, TemplateVersion]]:
    """``(template, latest published version)`` the organisation may instantiate."""
    found = []
    for template in visible_templates(organisation).order_by("scope", "name"):
        current = template.current
        if current is not None:
            found.append((template, current))
    return found
