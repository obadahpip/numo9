"""T-01-T07: MappingDecision — one per batch, kind and source key; audited; forced RLS."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("tenancy", "0008_practice_province"),
        ("xero_import", "0003_external_ref"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="MappingDecision",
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
                    "kind",
                    models.CharField(
                        choices=[
                            ("account", "Account"),
                            ("tax", "Tax code"),
                            ("gifi", "GIFI code"),
                            ("contact", "Contact"),
                            ("item", "Item"),
                            ("asset", "Fixed asset"),
                            ("column", "Column"),
                        ],
                        max_length=10,
                        verbose_name="kind",
                    ),
                ),
                ("source_key", models.CharField(max_length=255, verbose_name="source")),
                (
                    "suggestion",
                    models.JSONField(blank=True, default=dict, verbose_name="suggestion"),
                ),
                ("reason", models.TextField(blank=True, verbose_name="reason")),
                (
                    "decision",
                    models.CharField(
                        choices=[
                            ("pending", "To review"),
                            ("accepted", "Accepted"),
                            ("changed", "Changed"),
                            ("skipped", "Skipped"),
                        ],
                        default="pending",
                        max_length=10,
                        verbose_name="decision",
                    ),
                ),
                (
                    "final",
                    models.JSONField(blank=True, default=dict, verbose_name="final values"),
                ),
                (
                    "decided_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="decided at"),
                ),
                (
                    "batch",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="decisions",
                        to="xero_import.importbatch",
                        verbose_name="batch",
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
                    "decided_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="decided by",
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
                "verbose_name": "mapping decision",
                "verbose_name_plural": "mapping decisions",
                "ordering": ("batch", "kind", "source_key"),
                "indexes": [
                    models.Index(
                        fields=["batch", "kind", "decision"],
                        name="xero_decision_status_idx",
                    )
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("deleted_at__isnull", True)),
                        fields=("batch", "kind", "source_key"),
                        name="xero_decision_unique",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "kind__in",
                                [
                                    "account",
                                    "tax",
                                    "gifi",
                                    "contact",
                                    "item",
                                    "asset",
                                    "column",
                                ],
                            )
                        ),
                        name="xero_decision_kind_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("decision", "pending"),
                            ("decided_at__isnull", False),
                            _connector="OR",
                        ),
                        name="xero_decision_dated",
                    ),
                ],
            },
        ),
        EnableOrgRLS("xero_import_mappingdecision"),
    ]
