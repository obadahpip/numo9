"""Seed Numo9's default finance.cost_of_forgoing_discount formula in the Formula Registry
(FN-04-T04): (d/(1-d))*(365/(N-D)) — platform scope, approved, labelled
"Numo9 default — replace with client formula" (numo9.finance.formula_defaults)."""

from __future__ import annotations

from django.db import migrations

from numo9.finance.formula_defaults import DEFAULTS
from numo9.formulas.seeding import seed_operation


class Migration(migrations.Migration):
    dependencies = [
        ("finance", "0019_finance_settings_credit_terms_accounts"),
        ("formulas", "0001_formulas"),
    ]

    operations = [seed_operation(*DEFAULTS)]
