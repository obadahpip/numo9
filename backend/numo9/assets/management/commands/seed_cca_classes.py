"""``manage.py seed_cca_classes`` — load the Schedule II starter set of CCA classes (I-01-T03).

Idempotent: versions already in the table are left as they are; a re-run adds 0 rows.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction

from numo9.assets.cca import load_cca_seed, seed_cca_classes
from numo9.assets.models import CCAClass


class Command(BaseCommand):
    help = "Load the Schedule II starter set of CCA classes (idempotent)."

    def handle(self, *args: Any, **options: Any) -> None:
        with transaction.atomic():
            added = seed_cca_classes()
        total = CCAClass.objects.count()
        version = load_cca_seed()["version"]
        self.stdout.write(
            f"CCA classes ({version}): {added} added, {total - added} already present."
        )
