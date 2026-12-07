"""Provider accounts (P-06-T18): the Platform Owner's provider URL and credentials / webhook
secret, encrypted; platform data (no organisation, no RLS)."""

import uuid

from django.db import migrations, models

import numo9.security.fields


class Migration(migrations.Migration):
    dependencies = [
        ("taxproviders", "0006_webhook_event"),
    ]

    operations = [
        migrations.CreateModel(
            name="ProviderAccount",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "public_id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        unique=True,
                        verbose_name="public ID",
                    ),
                ),
                (
                    "provider_key",
                    models.CharField(max_length=40, unique=True, verbose_name="provider"),
                ),
                (
                    "environment",
                    models.CharField(
                        choices=[("sandbox", "Sandbox"), ("production", "Production")],
                        default="sandbox",
                        max_length=10,
                        verbose_name="environment",
                    ),
                ),
                ("base_url", models.URLField(blank=True, verbose_name="base URL")),
                (
                    "credentials",
                    numo9.security.fields.EncryptedField(
                        blank=True, verbose_name="credentials (encrypted)"
                    ),
                ),
                (
                    "webhook_secret",
                    numo9.security.fields.EncryptedField(
                        blank=True, verbose_name="webhook signing secret (encrypted)"
                    ),
                ),
                ("active", models.BooleanField(default=True, verbose_name="active")),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="created at"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="updated at"),
                ),
            ],
            options={
                "verbose_name": "provider account",
                "verbose_name_plural": "provider accounts",
                "ordering": ("provider_key",),
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("environment__in", ["sandbox", "production"])),
                        name="taxproviders_account_environment_valid",
                    )
                ],
            },
        ),
    ]
