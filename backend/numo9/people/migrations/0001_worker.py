"""The worker master (M-01-T02), with organisation row-level security."""

import uuid

import django.db.models.deletion
import django.db.models.functions.text
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("contacts", "0021_paymentterm_late_interest"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Worker",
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
                    "type",
                    models.CharField(
                        choices=[
                            ("employee", "Employee"),
                            ("contractor", "Contractor"),
                        ],
                        default="employee",
                        max_length=12,
                        verbose_name="type",
                    ),
                ),
                (
                    "employee_number",
                    models.CharField(
                        blank=True,
                        help_text="Unique in the organisation; the next number is used when left empty.",
                        max_length=20,
                        verbose_name="employee number",
                    ),
                ),
                (
                    "legal_first_name",
                    models.CharField(max_length=100, verbose_name="legal first name"),
                ),
                (
                    "legal_last_name",
                    models.CharField(max_length=100, verbose_name="legal last name"),
                ),
                (
                    "preferred_name",
                    models.CharField(blank=True, max_length=100, verbose_name="preferred name"),
                ),
                (
                    "date_of_birth",
                    models.DateField(blank=True, null=True, verbose_name="date of birth"),
                ),
                (
                    "language",
                    models.CharField(
                        choices=[
                            ("en-ca", "English (Canada)"),
                            ("fr-ca", "French (Canada)"),
                        ],
                        default="en-ca",
                        max_length=5,
                        verbose_name="language",
                    ),
                ),
                (
                    "email",
                    models.EmailField(blank=True, max_length=254, verbose_name="email"),
                ),
                (
                    "phone",
                    models.CharField(blank=True, max_length=20, verbose_name="telephone"),
                ),
                (
                    "address_line1",
                    models.CharField(blank=True, max_length=200, verbose_name="address line 1"),
                ),
                (
                    "address_line2",
                    models.CharField(blank=True, max_length=200, verbose_name="address line 2"),
                ),
                (
                    "city",
                    models.CharField(blank=True, max_length=100, verbose_name="city"),
                ),
                (
                    "province",
                    models.CharField(
                        blank=True,
                        choices=[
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
                    "postal_code",
                    models.CharField(blank=True, max_length=7, verbose_name="postal code"),
                ),
                (
                    "province_of_employment",
                    models.CharField(
                        choices=[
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
                        verbose_name="province of employment",
                    ),
                ),
                ("hire_date", models.DateField(verbose_name="hire date")),
                (
                    "termination_date",
                    models.DateField(blank=True, null=True, verbose_name="termination date"),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("draft", "Draft"),
                            ("active", "Active"),
                            ("on_leave", "On leave"),
                            ("terminated", "Terminated"),
                        ],
                        default="draft",
                        max_length=12,
                        verbose_name="status",
                    ),
                ),
                (
                    "pay_method",
                    models.CharField(
                        choices=[
                            ("direct_deposit", "Direct deposit"),
                            ("cheque", "Cheque"),
                        ],
                        default="cheque",
                        max_length=16,
                        verbose_name="pay method",
                    ),
                ),
                (
                    "contact",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="workers",
                        to="contacts.contact",
                        verbose_name="linked contact",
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
            ],
            options={
                "verbose_name": "worker",
                "verbose_name_plural": "workers",
                "ordering": ("legal_last_name", "legal_first_name", "id"),
                "indexes": [
                    models.Index(
                        fields=["organisation", "status"],
                        name="people_worker_org_status",
                    ),
                    models.Index(
                        fields=["organisation", "legal_last_name"],
                        name="people_worker_org_last_name",
                    ),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        models.F("organisation"),
                        django.db.models.functions.text.Lower("employee_number"),
                        condition=models.Q(
                            ("deleted_at__isnull", True),
                            models.Q(("employee_number", ""), _negated=True),
                        ),
                        name="people_worker_number_unique",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("termination_date__isnull", True),
                            ("termination_date__gte", models.F("hire_date")),
                            _connector="OR",
                        ),
                        name="people_worker_termination_after_hire",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("type__in", ["employee", "contractor"])),
                        name="people_worker_type_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "status__in",
                                ["draft", "active", "on_leave", "terminated"],
                            )
                        ),
                        name="people_worker_status_valid",
                    ),
                ],
            },
        ),
        EnableOrgRLS("people_worker"),
    ]
