"""T-01-T43: YtdOpening — year-to-date brought in from another payroll system; forced RLS."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("payroll", "0020_pay_run_approval_practice"),
        ("people", "0019_profile_change_requests"),
        ("tenancy", "0008_practice_province"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="YtdOpening",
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
                ("tax_year", models.PositiveIntegerField(verbose_name="tax year")),
                (
                    "as_at",
                    models.DateField(
                        help_text="The last day paid by the other payroll system.",
                        verbose_name="as at",
                    ),
                ),
                (
                    "amounts",
                    models.JSONField(blank=True, default=dict, verbose_name="amounts"),
                ),
                (
                    "source",
                    models.CharField(blank=True, max_length=60, verbose_name="source"),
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
                    "worker",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="ytd_openings",
                        to="people.worker",
                        verbose_name="worker",
                    ),
                ),
            ],
            options={
                "verbose_name": "year-to-date opening",
                "verbose_name_plural": "year-to-date openings",
                "ordering": ("tax_year", "worker_id"),
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("deleted_at__isnull", True)),
                        fields=("organisation", "worker", "tax_year"),
                        name="payroll_ytd_opening_unique",
                    )
                ],
            },
        ),
        EnableOrgRLS("payroll_ytdopening"),
    ]
