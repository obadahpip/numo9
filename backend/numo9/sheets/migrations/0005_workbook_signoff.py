"""Workbook sign-off — prepared by / reviewed by with times (L-03-T05); reviewer ≠ preparer."""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("sheets", "0004_sheet_versions"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="workbook",
            name="prepared_at",
            field=models.DateTimeField(blank=True, null=True, verbose_name="prepared at"),
        ),
        migrations.AddField(
            model_name="workbook",
            name="prepared_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to=settings.AUTH_USER_MODEL,
                verbose_name="prepared by",
            ),
        ),
        migrations.AddField(
            model_name="workbook",
            name="reviewed_at",
            field=models.DateTimeField(blank=True, null=True, verbose_name="reviewed at"),
        ),
        migrations.AddField(
            model_name="workbook",
            name="reviewed_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to=settings.AUTH_USER_MODEL,
                verbose_name="reviewed by",
            ),
        ),
        migrations.AddConstraint(
            model_name="workbook",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("reviewed_at__isnull", True),
                    ("prepared_at__isnull", False),
                    _connector="OR",
                ),
                name="sheets_workbook_reviewed_after_prepared",
            ),
        ),
        migrations.AddConstraint(
            model_name="workbook",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("reviewed_by__isnull", True),
                    ("prepared_by__isnull", True),
                    models.Q(("reviewed_by", models.F("prepared_by")), _negated=True),
                    _connector="OR",
                ),
                name="sheets_workbook_reviewer_not_preparer",
            ),
        ),
    ]
