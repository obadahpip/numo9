"""Project.hourly_rate (J-02-T03): the project's billing rate for time (task → project → person).

A nullable column without a default (no rewrite) and a CHECK on it; projects is a small table."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("projects", "0001_projects")]

    operations = [
        migrations.AddField(
            model_name="project",
            name="hourly_rate",
            field=models.DecimalField(
                blank=True,
                decimal_places=4,
                max_digits=18,
                null=True,
                verbose_name="hourly rate",
            ),
        ),
        migrations.AddConstraint(
            model_name="project",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("hourly_rate__isnull", True),
                    ("hourly_rate__gte", 0),
                    _connector="OR",
                ),
                name="projects_project_rate_not_negative",
            ),
        ),
    ]
