"""Numo9's own engagement report wording, v1 (K-06-T04): published, pending client review.

Publishes Compilation (CSRS 4200), Notice to reader (legacy) and Review engagement report in
English (numo9.packs.wording). Idempotent: a version that exists is left alone (published versions
never change; new wording is a new version in a new migration).
"""

from __future__ import annotations

from typing import Any

from django.db import migrations
from django.utils import timezone


def seed(apps: Any, schema_editor: Any) -> None:
    from numo9.packs.wording import NUMO9_V1

    EngagementTemplate = apps.get_model("packs", "EngagementTemplate")
    for kind, name, body in NUMO9_V1:
        EngagementTemplate.objects.get_or_create(
            scope="numo9",
            practice=None,
            type=kind,
            language="en-ca",
            version=1,
            defaults={
                "name": name,
                "body": body,
                "status": "published",
                "review_status": "pending_client_review",
                "published_at": timezone.now(),
            },
        )


def unseed(apps: Any, schema_editor: Any) -> None:
    EngagementTemplate = apps.get_model("packs", "EngagementTemplate")
    EngagementTemplate.objects.filter(scope="numo9", version=1, language="en-ca").delete()


class Migration(migrations.Migration):
    dependencies = [("packs", "0002_engagement_template")]

    operations = [migrations.RunPython(seed, unseed)]
