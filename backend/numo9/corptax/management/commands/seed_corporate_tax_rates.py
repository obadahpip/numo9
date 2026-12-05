"""``manage.py seed_corporate_tax_rates`` — add the seeded corporate tax rates that are missing
(G-08-T02); existing rows are never changed."""

from typing import Any

from django.core.management.base import BaseCommand

from numo9.corptax.rates import seed_corporate_tax_rates


class Command(BaseCommand):
    help = "Add the seeded federal and provincial corporate tax rates that are missing."

    def handle(self, *args: Any, **options: Any) -> None:
        added = seed_corporate_tax_rates()
        self.stdout.write(f"Corporate tax rates: {added} added.")
