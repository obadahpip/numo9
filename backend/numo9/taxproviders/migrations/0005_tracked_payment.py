"""Tracked provider payments (P-06-T13): every payment initiated through the gateway with its last
reported status and the poller's next check; forced RLS."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("taxproviders", "0004_bank_file"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="TrackedPayment",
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
                    "ref",
                    models.CharField(max_length=120, verbose_name="provider reference"),
                ),
                (
                    "idempotency_key",
                    models.CharField(max_length=120, verbose_name="idempotency key"),
                ),
                (
                    "obligation_ref",
                    models.CharField(blank=True, max_length=120, verbose_name="obligation"),
                ),
                ("amount_cents", models.BigIntegerField(verbose_name="amount (cents)")),
                (
                    "status",
                    models.CharField(max_length=16, verbose_name="normalised status"),
                ),
                (
                    "raw_status",
                    models.CharField(blank=True, max_length=40, verbose_name="provider status"),
                ),
                (
                    "confirmation_no",
                    models.CharField(blank=True, max_length=40, verbose_name="confirmation number"),
                ),
                (
                    "failure_reason",
                    models.CharField(blank=True, max_length=200, verbose_name="failure reason"),
                ),
                ("submitted_at", models.DateTimeField(verbose_name="submitted at")),
                (
                    "last_polled_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="last status check"),
                ),
                (
                    "next_poll_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="next status check"),
                ),
                (
                    "polls",
                    models.PositiveIntegerField(default=0, verbose_name="status checks"),
                ),
                (
                    "final_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="final at"),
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
                "verbose_name": "tracked provider payment",
                "verbose_name_plural": "tracked provider payments",
                "ordering": ("-submitted_at", "-id"),
                "indexes": [
                    models.Index(fields=["next_poll_at"], name="taxproviders_tracked_poll_idx")
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("provider_key", "ref"),
                        name="taxproviders_tracked_ref_unique",
                    ),
                    models.UniqueConstraint(
                        fields=("organisation", "provider_key", "idempotency_key"),
                        name="taxproviders_tracked_key_unique",
                    ),
                ],
            },
        ),
        EnableOrgRLS("taxproviders_trackedpayment"),
    ]
