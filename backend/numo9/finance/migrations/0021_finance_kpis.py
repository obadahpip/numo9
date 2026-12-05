"""FN-05-T10: the finance KPIs — seven default formulas kpi.finance.* in the Formula Registry
("Numo9 default — replace with client formula") and their KPI definitions (group finance,
is_default), numo9.finance.kpis."""

from __future__ import annotations

from django.db import migrations

from numo9.finance.kpis import FORMULAS, SPECS
from numo9.formulas.seeding import seed_operation as seed_formulas
from numo9.kpis.registry import seed_operation as seed_kpis


class Migration(migrations.Migration):
    dependencies = [
        ("finance", "0020_cost_of_forgoing_default_formula"),
        ("formulas", "0001_formulas"),
        ("kpis", "0003_starter_kpis"),
    ]

    operations = [seed_formulas(*FORMULAS), seed_kpis(*SPECS)]
