"""Remitter profile (N-07-T02): the organisation's remitter type per RP program account with
effective dates — one profile in force per date (GiST exclusion, btree_gist), forced RLS."""

import uuid

import django.contrib.postgres.constraints
import django.db.models.deletion
from django.conf import settings
from django.contrib.postgres.operations import BtreeGistExtension
from django.db import migrations, models

import numo9.people.models
from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    initial = True
    dependencies = [
        ("orgsettings", "0019_documents_show_currency_code"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        BtreeGistExtension(),
        migrations.CreateModel(
            name="RemitterProfile",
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
                    "remitter_type",
                    models.CharField(
                        choices=[
                            ("regular", "Regular (monthly)"),
                            ("quarterly", "Quarterly"),
                            ("accelerated_1", "Accelerated — threshold 1"),
                            ("accelerated_2", "Accelerated — threshold 2"),
                        ],
                        max_length=16,
                        verbose_name="remitter type",
                    ),
                ),
                ("effective_from", models.DateField(verbose_name="effective from")),
                (
                    "effective_to",
                    models.DateField(blank=True, null=True, verbose_name="effective to"),
                ),
                (
                    "amwa",
                    models.DecimalField(
                        blank=True,
                        decimal_places=2,
                        help_text="The AMWA the CRA based the remitter type on (for reference).",
                        max_digits=14,
                        null=True,
                        verbose_name="average monthly withholding amount (AMWA)",
                    ),
                ),
                (
                    "amwa_year",
                    models.PositiveSmallIntegerField(
                        blank=True, null=True, verbose_name="AMWA year"
                    ),
                ),
                (
                    "note",
                    models.CharField(blank=True, max_length=500, verbose_name="note"),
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
                    "registration",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="remitter_profiles",
                        to="orgsettings.taxregistration",
                        verbose_name="RP program account",
                    ),
                ),
            ],
            options={
                "verbose_name": "remitter profile",
                "verbose_name_plural": "remitter profiles",
                "ordering": ("-effective_from", "id"),
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "remitter_type__in",
                                [
                                    "regular",
                                    "quarterly",
                                    "accelerated_1",
                                    "accelerated_2",
                                ],
                            )
                        ),
                        name="remittances_profile_type_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("effective_to__isnull", True),
                            ("effective_to__gte", models.F("effective_from")),
                            _connector="OR",
                        ),
                        name="remittances_profile_period_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("amwa__isnull", True), ("amwa__gte", 0), _connector="OR"
                        ),
                        name="remittances_profile_amwa_positive",
                    ),
                    django.contrib.postgres.constraints.ExclusionConstraint(
                        condition=models.Q(("deleted_at__isnull", True)),
                        expressions=[
                            ("organisation", "="),
                            (
                                numo9.people.models.DateRange(
                                    "effective_from", "effective_to", models.Value("[]")
                                ),
                                "&&",
                            ),
                        ],
                        name="remittances_profile_no_overlap",
                        violation_error_code="remittances.profile.overlap",
                        violation_error_message="Another remitter profile is in force for some of these days.",
                    ),
                ],
            },
        ),
        EnableOrgRLS("remittances_remitterprofile"),
    ]
