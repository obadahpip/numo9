"""French engagement report wording placeholders (K-06-T12) — the French text comes in Phase 6.

One Numo9 **draft** per type in fr-ca, holding the English wording (numo9.packs.wording) and named
"[FR — Phase 6] …", pending client review. A draft is never used by a pack: until a French version
is written, reviewed and published, French packs print the published English wording
(``builtin_sections.render_engagement`` falls back to en-ca). Idempotent.
"""

from __future__ import annotations

from typing import Any

from django.db import migrations


def seed(apps: Any, schema_editor: Any) -> None:
    from numo9.packs.wording import NUMO9_V1

    EngagementTemplate = apps.get_model("packs", "EngagementTemplate")
    for kind, name, body in NUMO9_V1:
        EngagementTemplate.objects.get_or_create(
            scope="numo9",
            practice=None,
            type=kind,
            language="fr-ca",
            version=1,
            defaults={
                "name": f"[FR — Phase 6] {name}",
                "body": body,
                "status": "draft",
                "review_status": "pending_client_review",
            },
        )


def unseed(apps: Any, schema_editor: Any) -> None:
    EngagementTemplate = apps.get_model("packs", "EngagementTemplate")
    EngagementTemplate.objects.filter(scope="numo9", language="fr-ca", status="draft").delete()


class Migration(migrations.Migration):
    dependencies = [("packs", "0003_numo9_engagement_wording")]

    operations = [migrations.RunPython(seed, unseed)]
