"""Provincial payroll taxes (G-09-T06): the ones an organisation turns on (e.g. Ontario EHT) —
item codes and annual due date; forced RLS."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

import numo9.taxpayments.models
from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("taxpayments", "0001_tax_obligation"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ProvincialPayrollTax",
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
                    "jurisdiction",
                    models.CharField(max_length=2, verbose_name="province"),
                ),
                ("name", models.CharField(max_length=100, verbose_name="name")),
                (
                    "account_number",
                    models.CharField(blank=True, max_length=30, verbose_name="account number"),
                ),
                (
                    "item_codes",
                    models.JSONField(
                        default=numo9.taxpayments.models.default_item_codes,
                        verbose_name="pay item codes",
                    ),
                ),
                (
                    "due_month",
                    models.PositiveSmallIntegerField(
                        default=3, verbose_name="due month (next year)"
                    ),
                ),
                (
                    "due_day",
                    models.PositiveSmallIntegerField(default=15, verbose_name="due day"),
                ),
                ("active", models.BooleanField(default=True, verbose_name="active")),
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
                "verbose_name": "provincial payroll tax",
                "verbose_name_plural": "provincial payroll taxes",
                "ordering": ("jurisdiction", "name"),
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("deleted_at__isnull", True)),
                        fields=("organisation", "jurisdiction", "name"),
                        name="taxpay_provpayroll_unique",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("due_month__gte", 1),
                            ("due_month__lte", 12),
                            ("due_day__gte", 1),
                            ("due_day__lte", 31),
                        ),
                        name="taxpay_provpayroll_due_valid",
                    ),
                ],
            },
        ),
        EnableOrgRLS("taxpayments_provincialpayrolltax"),
    ]
