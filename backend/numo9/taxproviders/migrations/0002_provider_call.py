"""Provider call log (P-06-T05): one append-only row per adapter call — request redacted,
response encrypted, outcome, status, latency; forced RLS."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

import numo9.security.fields
from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("taxproviders", "0001_route_config"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ProviderCall",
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
                (
                    "operation",
                    models.CharField(
                        choices=[
                            ("quote", "Quote"),
                            ("initiate", "Initiate"),
                            ("status", "Status"),
                            ("cancel", "Cancel"),
                            ("health", "Health check"),
                            ("webhook", "Webhook"),
                        ],
                        max_length=10,
                        verbose_name="operation",
                    ),
                ),
                (
                    "idempotency_key",
                    models.CharField(blank=True, max_length=120, verbose_name="idempotency key"),
                ),
                (
                    "provider_ref",
                    models.CharField(blank=True, max_length=120, verbose_name="provider reference"),
                ),
                (
                    "request_hash",
                    models.CharField(blank=True, max_length=64, verbose_name="request hash"),
                ),
                (
                    "request",
                    models.JSONField(blank=True, default=dict, verbose_name="request (redacted)"),
                ),
                (
                    "response",
                    numo9.security.fields.EncryptedField(
                        blank=True, verbose_name="response (encrypted)"
                    ),
                ),
                (
                    "outcome",
                    models.CharField(
                        choices=[
                            ("ok", "Succeeded"),
                            ("error", "Error"),
                            ("timeout", "Timed out"),
                        ],
                        max_length=8,
                        verbose_name="outcome",
                    ),
                ),
                (
                    "status",
                    models.CharField(blank=True, max_length=16, verbose_name="normalised status"),
                ),
                (
                    "error_code",
                    models.CharField(blank=True, max_length=80, verbose_name="error code"),
                ),
                (
                    "http_status",
                    models.PositiveSmallIntegerField(
                        blank=True, null=True, verbose_name="HTTP status"
                    ),
                ),
                (
                    "latency_ms",
                    models.PositiveIntegerField(default=0, verbose_name="latency (ms)"),
                ),
                (
                    "attempt",
                    models.PositiveSmallIntegerField(default=1, verbose_name="attempt"),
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
                "verbose_name": "provider call",
                "verbose_name_plural": "provider calls",
                "ordering": ("-created_at", "-id"),
                "indexes": [
                    models.Index(
                        fields=["organisation", "idempotency_key"],
                        name="taxproviders_call_key_idx",
                    ),
                    models.Index(
                        fields=["provider_key", "provider_ref"],
                        name="taxproviders_call_ref_idx",
                    ),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "operation__in",
                                [
                                    "quote",
                                    "initiate",
                                    "status",
                                    "cancel",
                                    "health",
                                    "webhook",
                                ],
                            )
                        ),
                        name="taxproviders_call_operation_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("outcome__in", ["ok", "error", "timeout"])),
                        name="taxproviders_call_outcome_valid",
                    ),
                ],
            },
        ),
        EnableOrgRLS("taxproviders_providercall"),
    ]
