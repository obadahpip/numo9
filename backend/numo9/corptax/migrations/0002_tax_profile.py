"""G-08-T03: the organisation's corporate tax profile and its province allocations."""

import uuid
from decimal import Decimal

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("corptax", "0001_rates"),
        ("ledger", "0030_disposal_roles"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="TaxProfile",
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
                    "ccpc",
                    models.BooleanField(
                        default=True,
                        verbose_name="Canadian-controlled private corporation (CCPC)",
                    ),
                ),
                (
                    "business_limit_share",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("100.00"),
                        max_digits=5,
                        verbose_name="share of the business limit (%)",
                    ),
                ),
                (
                    "business_limit_reduction",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        help_text="Grind for taxable capital over $10M or passive income over $50,000.",
                        max_digits=5,
                        verbose_name="business limit reduction (%)",
                    ),
                ),
                (
                    "associated_group_note",
                    models.CharField(
                        blank=True, max_length=500, verbose_name="associated group note"
                    ),
                ),
                (
                    "first_tax_year_start",
                    models.DateField(
                        blank=True,
                        null=True,
                        verbose_name="first day of a short first tax year",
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
                    "expense_account",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="ledger.account",
                        verbose_name="income tax expense account",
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
                    "payable_account",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="ledger.account",
                        verbose_name="income tax payable account",
                    ),
                ),
            ],
            options={
                "verbose_name": "corporate tax profile",
                "verbose_name_plural": "corporate tax profiles",
            },
        ),
        migrations.CreateModel(
            name="ProvinceAllocation",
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
                    "province",
                    models.CharField(
                        choices=[
                            ("CA", "Federal"),
                            ("AB", "Alberta"),
                            ("BC", "British Columbia"),
                            ("MB", "Manitoba"),
                            ("NB", "New Brunswick"),
                            ("NL", "Newfoundland and Labrador"),
                            ("NS", "Nova Scotia"),
                            ("NT", "Northwest Territories"),
                            ("NU", "Nunavut"),
                            ("ON", "Ontario"),
                            ("PE", "Prince Edward Island"),
                            ("QC", "Quebec"),
                            ("SK", "Saskatchewan"),
                            ("YT", "Yukon"),
                        ],
                        max_length=2,
                        verbose_name="province",
                    ),
                ),
                (
                    "percent",
                    models.DecimalField(
                        decimal_places=2,
                        default=None,
                        max_digits=5,
                        verbose_name="allocation (%)",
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
                    "profile",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="allocations",
                        to="corptax.taxprofile",
                        verbose_name="tax profile",
                    ),
                ),
            ],
            options={
                "verbose_name": "province allocation",
                "verbose_name_plural": "province allocations",
                "ordering": ("province",),
            },
        ),
        migrations.AddConstraint(
            model_name="taxprofile",
            constraint=models.UniqueConstraint(
                condition=models.Q(("deleted_at__isnull", True)),
                fields=("organisation",),
                name="corptax_profile_one_per_org",
            ),
        ),
        migrations.AddConstraint(
            model_name="taxprofile",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("business_limit_share__gte", 0), ("business_limit_share__lte", 100)
                ),
                name="corptax_profile_share_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="taxprofile",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("business_limit_reduction__gte", 0),
                    ("business_limit_reduction__lte", 100),
                ),
                name="corptax_profile_reduction_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="provinceallocation",
            constraint=models.UniqueConstraint(
                condition=models.Q(("deleted_at__isnull", True)),
                fields=("profile", "province"),
                name="corptax_allocation_one_per_province",
            ),
        ),
        migrations.AddConstraint(
            model_name="provinceallocation",
            constraint=models.CheckConstraint(
                condition=models.Q(("percent__gt", 0), ("percent__lte", 100)),
                name="corptax_allocation_percent_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="provinceallocation",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("province", "CA"), _negated=True),
                    (
                        "province__in",
                        [
                            "CA",
                            "AB",
                            "BC",
                            "MB",
                            "NB",
                            "NL",
                            "NS",
                            "NT",
                            "NU",
                            "ON",
                            "PE",
                            "QC",
                            "SK",
                            "YT",
                        ],
                    ),
                ),
                name="corptax_allocation_province_valid",
            ),
        ),
        EnableOrgRLS("corptax_taxprofile"),
        EnableOrgRLS("corptax_provinceallocation"),
    ]
