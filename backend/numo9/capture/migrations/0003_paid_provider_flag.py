"""E-05-T20: the ``capture.paid_provider`` feature flag, off for everyone (switched per organisation in
the console once the Client elects a paid reader — ADR-0012, register SP-09)."""

from django.db import migrations

FLAG = "capture.paid_provider"
NOTE = (
    "Read this organisation's receipts and bills with the paid reader (Azure AI Document "
    "Intelligence) instead of the on-server engine — E-05-T20, ADR-0012. Off by default; needs "
    "the reader configured and its region allowed."
)


def create_flag(apps, schema_editor):  # type: ignore[no-untyped-def]
    FeatureFlag = apps.get_model("platform", "FeatureFlag")
    FeatureFlag.objects.get_or_create(name=FLAG, defaults={"everyone": False, "note": NOTE})


def remove_flag(apps, schema_editor):  # type: ignore[no-untyped-def]
    apps.get_model("platform", "FeatureFlag").objects.filter(name=FLAG).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("capture", "0002_supplier_hints"),
        ("platform", "0003_feature_flags"),
    ]

    operations = [migrations.RunPython(create_flag, remove_flag)]
