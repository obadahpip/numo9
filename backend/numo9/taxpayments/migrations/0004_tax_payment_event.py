"""Tax payment events (G-09-T09): the append-only status history of a payment (UPDATE / DELETE
refused by a trigger); forced RLS."""

import uuid

import django.db.models.deletion
import pgtrigger.compiler
import pgtrigger.migrations
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("taxpayments", "0003_tax_payment"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="TaxPaymentEvent",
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
                    "from_status",
                    models.CharField(blank=True, max_length=20, verbose_name="from"),
                ),
                ("to_status", models.CharField(max_length=20, verbose_name="to")),
                (
                    "source",
                    models.CharField(
                        choices=[
                            ("person", "Person"),
                            ("provider", "Payment provider"),
                            ("poller", "Status check"),
                            ("webhook", "Provider notification"),
                            ("system", "Numo9"),
                        ],
                        max_length=10,
                        verbose_name="source",
                    ),
                ),
                (
                    "note",
                    models.CharField(blank=True, max_length=300, verbose_name="note"),
                ),
                (
                    "data",
                    models.JSONField(blank=True, default=dict, verbose_name="data"),
                ),
                (
                    "actor",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="actor",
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
                (
                    "payment",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="events",
                        to="taxpayments.taxpayment",
                        verbose_name="payment",
                    ),
                ),
            ],
            options={
                "verbose_name": "tax payment event",
                "verbose_name_plural": "tax payment events",
                "ordering": ("created_at", "id"),
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "source__in",
                                ["person", "provider", "poller", "webhook", "system"],
                            )
                        ),
                        name="taxpay_event_source_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "to_status__in",
                                [
                                    "scheduled",
                                    "awaiting_approval",
                                    "initiated",
                                    "submitted",
                                    "confirmed",
                                    "failed",
                                    "cancelled",
                                    "needs_review",
                                ],
                            )
                        ),
                        name="taxpay_event_status_valid",
                    ),
                ],
            },
        ),
        pgtrigger.migrations.AddTrigger(
            model_name="taxpaymentevent",
            trigger=pgtrigger.compiler.Trigger(
                name="append_only",
                sql=pgtrigger.compiler.UpsertTriggerSql(
                    func="RAISE EXCEPTION 'pgtrigger: Cannot update or delete rows from % table', TG_TABLE_NAME;",
                    hash="77a6abdc754c7b3d64d5d051abefbb8040844144",
                    operation="UPDATE OR DELETE",
                    pgid="pgtrigger_append_only_32847",
                    table="taxpayments_taxpaymentevent",
                    when="BEFORE",
                ),
            ),
        ),
        EnableOrgRLS("taxpayments_taxpaymentevent"),
    ]
