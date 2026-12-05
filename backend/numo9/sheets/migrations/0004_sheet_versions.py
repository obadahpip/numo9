"""Sheet versions — snapshots on save points and sign-offs (L-03-T04), with row-level security."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("sheets", "0003_sheet_templates"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="SheetVersion",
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
                ("number", models.PositiveIntegerField(verbose_name="version")),
                (
                    "reason",
                    models.CharField(
                        choices=[
                            ("save_point", "Save point"),
                            ("prepared", "Prepared"),
                            ("reviewed", "Reviewed"),
                            ("created", "Created from template"),
                        ],
                        max_length=12,
                        verbose_name="reason",
                    ),
                ),
                (
                    "note",
                    models.CharField(blank=True, max_length=200, verbose_name="note"),
                ),
                ("snapshot", models.JSONField(default=dict, verbose_name="snapshot")),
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
                    "workbook",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="versions",
                        to="sheets.workbook",
                        verbose_name="workbook",
                    ),
                ),
            ],
            options={
                "verbose_name": "sheet version",
                "verbose_name_plural": "sheet versions",
                "ordering": ("workbook", "-number"),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("workbook", "number"),
                        name="sheets_sheetversion_number_unique",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "reason__in",
                                ["save_point", "prepared", "reviewed", "created"],
                            )
                        ),
                        name="sheets_sheetversion_reason_valid",
                    ),
                ],
            },
        ),
        EnableOrgRLS("sheets_sheetversion"),
    ]
