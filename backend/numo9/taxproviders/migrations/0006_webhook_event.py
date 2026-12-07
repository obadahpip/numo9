"""Provider webhook events (P-06-T14): each signed event once per provider + event id (dedupe);
forced RLS."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("taxproviders", "0005_tracked_payment"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ProviderWebhookEvent",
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
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="created at"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="updated at"),
                ),
                (
                    "deleted_at",
                    models.DateTimeField(
                        blank=True, editable=False, null=True, verbose_name="deleted at"
                    ),
                ),
                (
                    "provider_key",
                    models.CharField(max_length=40, verbose_name="provider"),
                ),
                ("event_id", models.CharField(max_length=120, verbose_name="event ID")),
                (
                    "ref",
                    models.CharField(max_length=120, verbose_name="provider reference"),
                ),
                (
                    "raw_status",
                    models.CharField(blank=True, max_length=40, verbose_name="provider status"),
                ),
                (
                    "body_sha256",
                    models.CharField(max_length=64, verbose_name="body SHA-256"),
                ),
                (
                    "outcome",
                    models.CharField(
                        choices=[("applied", "Applied"), ("unchanged", "No change")],
                        max_length=10,
                        verbose_name="outcome",
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="created by",
                    ),
                ),
                (
                    "organisation",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="%(app_label)s_%(class)s_set",
                        to="tenancy.organisation",
                        verbose_name="organisation",
                    ),
                ),
            ],
            options={
                "verbose_name": "provider webhook event",
                "verbose_name_plural": "provider webhook events",
                "ordering": ("-created_at", "-id"),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("provider_key", "event_id"),
                        name="taxproviders_webhook_event_once",
                    )
                ],
            },
        ),
        EnableOrgRLS("taxproviders_providerwebhookevent"),
    ]
