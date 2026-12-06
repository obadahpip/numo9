"""Remittance (N-07-T05): one remitting period's source deductions owed to the CRA, aggregated
from posted pay runs by pay date; one per agency, RP account and period; forced RLS."""

import uuid
from decimal import Decimal

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("orgsettings", "0019_documents_show_currency_code"),
        ("remittances", "0003_seed_remittance_rules"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Remittance",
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
                    "agency",
                    models.CharField(
                        choices=[
                            ("cra", "Canada Revenue Agency"),
                            ("rq", "Revenu Québec"),
                        ],
                        default="cra",
                        max_length=3,
                        verbose_name="agency",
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
                ("period_start", models.DateField(verbose_name="period start")),
                ("period_end", models.DateField(verbose_name="period end")),
                (
                    "nominal_due_date",
                    models.DateField(verbose_name="due date before adjustment"),
                ),
                ("due_date", models.DateField(verbose_name="due date")),
                (
                    "holidays_checked",
                    models.BooleanField(default=True, verbose_name="holidays checked"),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("open", "Open"),
                            ("due", "Due"),
                            ("overdue", "Overdue"),
                            ("paid", "Paid"),
                        ],
                        default="open",
                        max_length=8,
                        verbose_name="status",
                    ),
                ),
                (
                    "cpp_employee",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="CPP — employee",
                    ),
                ),
                (
                    "cpp_employer",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="CPP — employer",
                    ),
                ),
                (
                    "cpp2_employee",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="CPP2 — employee",
                    ),
                ),
                (
                    "cpp2_employer",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="CPP2 — employer",
                    ),
                ),
                (
                    "ei_employee",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="EI — employee",
                    ),
                ),
                (
                    "ei_employer",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="EI — employer",
                    ),
                ),
                (
                    "income_tax",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="income tax",
                    ),
                ),
                (
                    "amount",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="remittance amount",
                    ),
                ),
                (
                    "rq_amount",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="owed to Revenu Québec",
                    ),
                ),
                (
                    "gross_payroll",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="gross payroll",
                    ),
                ),
                (
                    "employee_count",
                    models.PositiveIntegerField(
                        default=0, verbose_name="employees in the last pay period"
                    ),
                ),
                (
                    "run_count",
                    models.PositiveIntegerField(default=0, verbose_name="pay runs"),
                ),
                (
                    "paid_amount",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="paid",
                    ),
                ),
                (
                    "recalculated_after_payment",
                    models.BooleanField(default=False, verbose_name="recalculated after payment"),
                ),
                (
                    "calculated_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="calculated at"),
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
                        related_name="remittances",
                        to="remittances.remitterprofile",
                        verbose_name="remitter profile",
                    ),
                ),
                (
                    "registration",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="remittances",
                        to="orgsettings.taxregistration",
                        verbose_name="RP program account",
                    ),
                ),
            ],
            options={
                "verbose_name": "remittance",
                "verbose_name_plural": "remittances",
                "ordering": ("-period_start", "id"),
                "indexes": [
                    models.Index(
                        fields=["organisation", "due_date"],
                        name="remittances_org_due_date",
                    ),
                    models.Index(fields=["organisation", "status"], name="remittances_org_status"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("deleted_at__isnull", True)),
                        fields=(
                            "organisation",
                            "agency",
                            "registration",
                            "period_start",
                        ),
                        name="remittances_remittance_one_per_period",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("agency__in", ["cra", "rq"])),
                        name="remittances_remittance_agency_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["open", "due", "overdue", "paid"])),
                        name="remittances_remittance_status_valid",
                    ),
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
                        name="remittances_remittance_type_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("period_end__gte", models.F("period_start"))),
                        name="remittances_remittance_period_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("due_date__gte", models.F("nominal_due_date")),
                            ("nominal_due_date__gt", models.F("period_end")),
                        ),
                        name="remittances_remittance_due_after_period",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("paid_amount__gte", 0)),
                        name="remittances_remittance_paid_positive",
                    ),
                ],
            },
        ),
        EnableOrgRLS("remittances_remittance"),
    ]
