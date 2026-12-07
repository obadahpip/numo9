# O-05-T02: the client portal flag of an organisation membership.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("tenancy", "0009_organisation_language_defaults"),
    ]

    operations = [
        migrations.AddField(
            model_name="organisationmember",
            name="portal_access",
            field=models.BooleanField(
                db_default=True,
                default=True,
                help_text="The person may open the organisation's client portal.",
                verbose_name="client portal access",
            ),
        ),
    ]
