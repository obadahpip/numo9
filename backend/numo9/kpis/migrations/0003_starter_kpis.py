"""H-13-T05: Numo9's starter KPI set — nine default formulas kpi.inventory.* in the Formula Registry
("Numo9 default — replace with client formula") and their KPI definitions (is_default)."""

from django.db import migrations

from numo9.formulas.seeding import seed_operation as seed_formulas
from numo9.kpis.defaults import FORMULAS, SPECS
from numo9.kpis.registry import seed_operation as seed_kpis


class Migration(migrations.Migration):
    dependencies = [
        ("formulas", "0001_formulas"),
        ("kpis", "0002_kpi_definitions_thresholds"),
    ]

    operations = [seed_formulas(*FORMULAS), seed_kpis(*SPECS)]
