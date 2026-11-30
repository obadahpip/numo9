"""Base currency: any ISO code, CAD by default; locked after the first posting (R-01-T06)."""

from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("orgsettings", "0016_po_match_tolerance"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="organisationsettings",
            name="orgsettings_base_currency_cad",
        ),
        migrations.AddConstraint(
            model_name="organisationsettings",
            constraint=models.CheckConstraint(
                condition=models.Q(("base_currency__regex", "^[A-Z]{3}$")),
                name="orgsettings_base_currency_iso",
            ),
        ),
    ]
