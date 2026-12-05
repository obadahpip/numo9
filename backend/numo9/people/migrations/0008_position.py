"""Positions (M-02-T04): title unique per department, FTE above 0, pay grade range; forced RLS."""

import uuid
from decimal import Decimal

import django.db.models.deletion
import django.db.models.functions.text
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("people", "0007_department"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Position",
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
                ("title", models.CharField(max_length=120, verbose_name="title")),
                (
                    "fte",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("1.00"),
                        max_digits=6,
                        verbose_name="FTE",
                    ),
                ),
                (
                    "pay_grade_min",
                    models.DecimalField(
                        blank=True,
                        decimal_places=2,
                        max_digits=12,
                        null=True,
                        verbose_name="pay grade minimum",
                    ),
                ),
                (
                    "pay_grade_max",
                    models.DecimalField(
                        blank=True,
                        decimal_places=2,
                        max_digits=12,
                        null=True,
                        verbose_name="pay grade maximum",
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
                    "department",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="positions",
                        to="people.department",
                        verbose_name="department",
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
                "verbose_name": "position",
                "verbose_name_plural": "positions",
                "ordering": ("department", "title"),
                "constraints": [
                    models.UniqueConstraint(
                        models.F("department"),
                        django.db.models.functions.text.Lower("title"),
                        condition=models.Q(("deleted_at__isnull", True)),
                        name="people_position_title_unique",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("fte__gt", 0)),
                        name="people_position_fte_positive",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("pay_grade_min__isnull", True),
                                ("pay_grade_min__gte", 0),
                                _connector="OR",
                            ),
                            models.Q(
                                ("pay_grade_max__isnull", True),
                                ("pay_grade_max__gte", 0),
                                _connector="OR",
                            ),
                        ),
                        name="people_position_grade_not_negative",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("pay_grade_min__isnull", True),
                            ("pay_grade_max__isnull", True),
                            ("pay_grade_max__gte", models.F("pay_grade_min")),
                            _connector="OR",
                        ),
                        name="people_position_grade_order",
                    ),
                ],
            },
        ),
        EnableOrgRLS("people_position"),
    ]
