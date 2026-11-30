"""Currencies, enabled currencies, published and organisation exchange rates (R-01-T01)."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

import numo9.contacts.validators
from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Currency",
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
                    "code",
                    models.CharField(max_length=3, unique=True, verbose_name="code"),
                ),
                ("name", models.CharField(max_length=80, verbose_name="name")),
                (
                    "name_fr",
                    models.CharField(blank=True, max_length=80, verbose_name="French name"),
                ),
                (
                    "minor_units",
                    models.PositiveSmallIntegerField(default=2, verbose_name="decimals"),
                ),
                ("is_active", models.BooleanField(default=True, verbose_name="active")),
            ],
            options={
                "verbose_name": "currency",
                "verbose_name_plural": "currencies",
                "ordering": ("code",),
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("code__regex", "^[A-Z]{3}$")),
                        name="currencies_currency_code_iso",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("minor_units__lte", 4)),
                        name="currencies_currency_minor_units_max",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="FeedRate",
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
                    "provider",
                    models.CharField(default="boc", max_length=16, verbose_name="provider"),
                ),
                ("date", models.DateField(verbose_name="date")),
                (
                    "currency",
                    models.CharField(
                        max_length=3,
                        validators=[numo9.contacts.validators.validate_currency],
                        verbose_name="currency",
                    ),
                ),
                (
                    "rate",
                    models.DecimalField(decimal_places=10, max_digits=20, verbose_name="rate"),
                ),
                (
                    "fetched_at",
                    models.DateTimeField(auto_now=True, verbose_name="fetched at"),
                ),
            ],
            options={
                "verbose_name": "published exchange rate",
                "verbose_name_plural": "published exchange rates",
                "ordering": ("-date", "currency"),
                "indexes": [
                    models.Index(
                        fields=["currency", "date"],
                        name="currencies_feed_currency_date",
                    )
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("provider", "date", "currency"),
                        name="currencies_feedrate_one_per_day",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("rate__gt", 0)),
                        name="currencies_feedrate_rate_positive",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ExchangeRate",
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
                ("date", models.DateField(verbose_name="date")),
                (
                    "from_currency",
                    models.CharField(
                        max_length=3,
                        validators=[numo9.contacts.validators.validate_currency],
                        verbose_name="from currency",
                    ),
                ),
                (
                    "to_currency",
                    models.CharField(
                        max_length=3,
                        validators=[numo9.contacts.validators.validate_currency],
                        verbose_name="to currency",
                    ),
                ),
                (
                    "rate",
                    models.DecimalField(decimal_places=10, max_digits=20, verbose_name="rate"),
                ),
                (
                    "source",
                    models.CharField(
                        choices=[("manual", "Manual"), ("import", "Imported")],
                        default="manual",
                        max_length=8,
                        verbose_name="source",
                    ),
                ),
                (
                    "reason",
                    models.CharField(blank=True, max_length=500, verbose_name="reason"),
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
                "verbose_name": "exchange rate",
                "verbose_name_plural": "exchange rates",
                "ordering": ("-date", "from_currency"),
                "indexes": [
                    models.Index(
                        fields=["organisation", "from_currency", "to_currency", "date"],
                        name="currencies_rate_pair_date",
                    )
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("deleted_at__isnull", True)),
                        fields=(
                            "organisation",
                            "date",
                            "from_currency",
                            "to_currency",
                            "source",
                        ),
                        name="currencies_exchangerate_one_per_day",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("rate__gt", 0)),
                        name="currencies_exchangerate_rate_positive",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("from_currency", models.F("to_currency")), _negated=True
                        ),
                        name="currencies_exchangerate_two_currencies",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("source__in", ["manual", "import"])),
                        name="currencies_exchangerate_source_valid",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="OrgCurrency",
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
                    "currency",
                    models.CharField(
                        max_length=3,
                        validators=[numo9.contacts.validators.validate_currency],
                        verbose_name="currency",
                    ),
                ),
                (
                    "is_enabled",
                    models.BooleanField(default=True, verbose_name="enabled"),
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
                "verbose_name": "organisation currency",
                "verbose_name_plural": "organisation currencies",
                "ordering": ("currency",),
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("deleted_at__isnull", True)),
                        fields=("organisation", "currency"),
                        name="currencies_orgcurrency_one_per_org",
                    )
                ],
            },
        ),
        EnableOrgRLS("currencies_orgcurrency"),
        EnableOrgRLS("currencies_exchangerate"),
    ]
