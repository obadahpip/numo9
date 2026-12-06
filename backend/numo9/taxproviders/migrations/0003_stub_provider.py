"""The sandbox provider's side (P-06-T07): its controls per organisation and the payments it
holds (deterministic references, idempotency key unique per organisation); forced RLS."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("taxproviders", "0002_provider_call"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="StubPayment",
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
                    "ref",
                    models.CharField(max_length=40, unique=True, verbose_name="reference"),
                ),
                (
                    "idempotency_key",
                    models.CharField(max_length=120, verbose_name="idempotency key"),
                ),
                (
                    "request_hash",
                    models.CharField(max_length=64, verbose_name="request hash"),
                ),
                (
                    "obligation_ref",
                    models.CharField(blank=True, max_length=120, verbose_name="obligation"),
                ),
                ("amount_cents", models.BigIntegerField(verbose_name="amount (cents)")),
                (
                    "raw_status",
                    models.CharField(default="pending", max_length=24, verbose_name="stub status"),
                ),
                (
                    "outcome",
                    models.CharField(
                        choices=[
                            ("confirm", "Confirm"),
                            ("fail", "Fail"),
                            ("pending", "Stay pending"),
                            ("unknown", "Unknown status (needs review)"),
                        ],
                        max_length=8,
                        verbose_name="outcome",
                    ),
                ),
                (
                    "delay_seconds",
                    models.PositiveIntegerField(default=0, verbose_name="delay (seconds)"),
                ),
                (
                    "confirmation_no",
                    models.CharField(blank=True, max_length=40, verbose_name="confirmation number"),
                ),
                (
                    "failure_reason",
                    models.CharField(blank=True, max_length=200, verbose_name="failure reason"),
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
                "verbose_name": "sandbox payment",
                "verbose_name_plural": "sandbox payments",
                "ordering": ("-created_at", "-id"),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("organisation", "idempotency_key"),
                        name="taxproviders_stub_key_unique",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("amount_cents__gt", 0)),
                        name="taxproviders_stub_amount_positive",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="StubSettings",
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
                    "delay_seconds",
                    models.PositiveIntegerField(
                        default=0, verbose_name="delay before the outcome (seconds)"
                    ),
                ),
                (
                    "forced_outcome",
                    models.CharField(
                        choices=[
                            ("confirm", "Confirm"),
                            ("fail", "Fail"),
                            ("pending", "Stay pending"),
                            ("unknown", "Unknown status (needs review)"),
                        ],
                        default="confirm",
                        max_length=8,
                        verbose_name="outcome of new payments",
                    ),
                ),
                (
                    "fail_on_nth",
                    models.PositiveIntegerField(
                        blank=True,
                        help_text="The n-th new initiate (counting from 1) answers as if the provider were down.",
                        null=True,
                        verbose_name="fail the n-th new payment",
                    ),
                ),
                (
                    "fee_cents",
                    models.PositiveIntegerField(default=0, verbose_name="fee (cents)"),
                ),
                (
                    "refuse_cancel",
                    models.BooleanField(default=False, verbose_name="refuse cancellations"),
                ),
                (
                    "initiate_count",
                    models.PositiveIntegerField(default=0, verbose_name="new initiates so far"),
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
                "verbose_name": "sandbox provider settings",
                "verbose_name_plural": "sandbox provider settings",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("organisation",), name="taxproviders_stub_settings_org"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "forced_outcome__in",
                                ["confirm", "fail", "pending", "unknown"],
                            )
                        ),
                        name="taxproviders_stub_settings_outcome_valid",
                    ),
                ],
            },
        ),
        EnableOrgRLS("taxproviders_stubpayment"),
        EnableOrgRLS("taxproviders_stubsettings"),
    ]
