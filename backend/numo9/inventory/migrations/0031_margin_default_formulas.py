"""Seed Numo9's default margin formulas in the Formula Registry (H-12-T03): inventory.contribution_margin,
inventory.cm_ratio and inventory.gross_margin_pct — platform scope, approved, labelled "Numo9
default — replace with client formula" (numo9.inventory.pricing_formulas)."""

from __future__ import annotations

from django.db import migrations

from numo9.formulas.seeding import seed_operation
from numo9.inventory.pricing_formulas import DEFAULTS


class Migration(migrations.Migration):
    dependencies = [
        ("inventory", "0030_variable_cost_rule"),
        ("formulas", "0001_formulas"),
    ]

    operations = [seed_operation(*DEFAULTS)]
