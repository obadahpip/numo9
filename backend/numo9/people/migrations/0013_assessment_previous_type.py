"""Worker classification (N-11-T05): the worker type in force before a determination took
effect (db_default "", so existing rows are unaffected)."""

from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("people", "0012_classification_assessment"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="classificationassessment",
            name="previous_type",
            field=models.CharField(
                blank=True,
                choices=[("employee", "Employee"), ("contractor", "Contractor")],
                db_default="",
                default="",
                help_text="The worker type in force the day before the determination took effect.",
                max_length=12,
                verbose_name="type before",
            ),
        ),
        migrations.AddConstraint(
            model_name="classificationassessment",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("previous_type", ""),
                    ("previous_type__in", ["employee", "contractor"]),
                    _connector="OR",
                ),
                name="people_assessment_previous_type_valid",
            ),
        ),
    ]
