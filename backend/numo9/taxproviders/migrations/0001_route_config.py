"""Tax-payment route per organisation (P-06-T04): provider / bank file / assisted only, the
provider key, the default bank account; one live row per organisation; forced RLS."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("banking", "0009_reconciliation_settings"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="TaxPaymentRouteConfig",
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
                    "route",
                    models.CharField(
                        choices=[
                            ("provider", "Payment provider"),
                            ("bank_file", "Bank bill-payment file"),
                            (
                                "assisted_only",
                                "Assisted only (pay on the CRA or Revenu Québec site)",
                            ),
                        ],
                        default="assisted_only",
                        max_length=16,
                        verbose_name="route",
                    ),
                ),
                (
                    "provider_key",
                    models.CharField(blank=True, max_length=40, verbose_name="provider"),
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
                    "source_account",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="banking.bankaccount",
                        verbose_name="default bank account",
                    ),
                ),
            ],
            options={
                "verbose_name": "tax-payment route",
                "verbose_name_plural": "tax-payment routes",
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("deleted_at__isnull", True)),
                        fields=("organisation",),
                        name="taxproviders_route_one_per_org",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("route__in", ["provider", "bank_file", "assisted_only"])
                        ),
                        name="taxproviders_route_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("route", "provider"), _negated=True),
                            models.Q(("provider_key", ""), _negated=True),
                            _connector="OR",
                        ),
                        name="taxproviders_route_provider_key",
                    ),
                ],
            },
        ),
        EnableOrgRLS("taxproviders_taxpaymentrouteconfig"),
    ]
