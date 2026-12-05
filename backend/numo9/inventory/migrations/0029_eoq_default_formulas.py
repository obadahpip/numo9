"""Seed Numo9's default reorder formulas in the Formula Registry (H-11-T05): inventory.eoq,
inventory.safety_stock and inventory.reorder_point — platform scope, approved, labelled
"Numo9 default — replace with client formula" (numo9.inventory.eoq_formulas)."""

from __future__ import annotations

from django.db import migrations

from numo9.formulas.seeding import seed_operation
from numo9.inventory.eoq_formulas import DEFAULTS


class Migration(migrations.Migration):
    dependencies = [
        ("inventory", "0028_analytics_movement_settings"),
        ("formulas", "0001_formulas"),
    ]

    operations = [seed_operation(*DEFAULTS)]
