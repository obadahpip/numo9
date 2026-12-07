"""Numo9's French engagement report wording, v1 (X-02-T38): published, pending client review.

The fr-ca v1 rows were drafts holding the English wording (``0004_fr_wording_placeholders``).
This migration writes the French texts (``numo9.packs.wording_fr``) into those drafts and
publishes them. A French pack then prints French wording instead of falling back to en-ca.
Only a draft that still holds the English placeholder is changed; anything else is left alone.
A fr-ca v1 that is missing is created. Reversing puts the placeholder drafts back.
"""

from __future__ import annotations

from typing import Any

from django.db import migrations
from django.utils import timezone


def publish(apps: Any, schema_editor: Any) -> None:
    from numo9.packs.wording import NUMO9_V1
    from numo9.packs.wording_fr import NUMO9_V1_FR

    EngagementTemplate = apps.get_model("packs", "EngagementTemplate")
    english = {kind: body for kind, _name, body in NUMO9_V1}
    for kind, name, body in NUMO9_V1_FR:
        row, created = EngagementTemplate.objects.get_or_create(
            scope="numo9",
            practice=None,
            type=kind,
            language="fr-ca",
            version=1,
            defaults={
                "name": name,
                "body": body,
                "status": "published",
                "review_status": "pending_client_review",
                "published_at": timezone.now(),
            },
        )
        if created or row.status != "draft" or row.body != english[kind]:
            continue
        row.name, row.body = name, body
        row.status, row.published_at = "published", timezone.now()
        row.review_status = "pending_client_review"
        row.save(
            update_fields=["name", "body", "status", "published_at", "review_status", "updated_at"]
        )


def unpublish(apps: Any, schema_editor: Any) -> None:
    from numo9.packs.wording import NUMO9_V1
    from numo9.packs.wording_fr import NUMO9_V1_FR

    EngagementTemplate = apps.get_model("packs", "EngagementTemplate")
    french = {kind: body for kind, _name, body in NUMO9_V1_FR}
    for kind, name, body in NUMO9_V1:
        EngagementTemplate.objects.filter(
            scope="numo9", practice=None, type=kind, language="fr-ca", version=1, body=french[kind]
        ).update(name=f"[FR — Phase 6] {name}", body=body, status="draft", published_at=None)


class Migration(migrations.Migration):
    dependencies = [("packs", "0004_fr_wording_placeholders")]

    operations = [migrations.RunPython(publish, unpublish)]
