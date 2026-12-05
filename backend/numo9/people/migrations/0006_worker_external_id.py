"""Stable external ID on the worker for imports (M-01-T15): unique per organisation among live
workers (case ignored); existing rows get an empty value."""

import django.db.models.functions.text
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("contacts", "0021_paymentterm_late_interest"),
        ("people", "0005_employment_period"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="worker",
            name="external_id",
            field=models.CharField(
                blank=True,
                db_default="",
                default="",
                help_text="Stable id from the previous payroll system; imports match on it.",
                max_length=100,
                verbose_name="external ID",
            ),
        ),
        migrations.AddConstraint(
            model_name="worker",
            constraint=models.UniqueConstraint(
                models.F("organisation"),
                django.db.models.functions.text.Lower("external_id"),
                condition=models.Q(
                    ("deleted_at__isnull", True),
                    models.Q(("external_id", ""), _negated=True),
                ),
                name="people_worker_external_id_unique",
            ),
        ),
    ]
