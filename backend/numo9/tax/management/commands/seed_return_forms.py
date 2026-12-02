"""``manage.py seed_return_forms`` — store the return-form editions of
``numo9/tax/data/return_forms_ca.json`` (G-04-T01).

Idempotent: editions already stored are kept (unconfirmed ones follow the file); a re-run adds 0.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction

from numo9.tax.models import ReturnForm
from numo9.tax.return_forms import load_seed, seed_return_forms


class Command(BaseCommand):
    help = "Store the sales-tax return form editions (GST34, FPZ-500) from the data file."

    def handle(self, *args: Any, **options: Any) -> None:
        with transaction.atomic():
            added = seed_return_forms()
        total = ReturnForm.objects.count()
        version = load_seed()["version"]
        self.stdout.write(
            f"Return forms ({version}): {added} added, {total - added} already present."
        )
