"""``manage.py undo_import_batch <batch id> [--reason …] [--user <email>]`` (T-01-T51): undo an
import before it is finalised (``numo9.xero_import.undo``)."""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.tenancy.context import org_context
from numo9.xero_import.models import ImportBatch
from numo9.xero_import.undo import UndoRefused, undo_batch

from ._common import user_of


class Command(BaseCommand):
    help = "Undo a Xero import batch that isn't finalised."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("batch", help="The batch's public id.")
        parser.add_argument("--reason", default="", help="Why (kept in the audit log).")
        parser.add_argument("--user", help="E-mail of the person the undo is attributed to.")

    def handle(self, *args: Any, **options: Any) -> None:
        from numo9.tenancy.models import Organisation

        found = None
        for organisation in Organisation.objects.order_by("pk").iterator():
            with org_context(organisation):  # batches are behind row-level security
                found = ImportBatch.objects.filter(public_id=options["batch"]).first()
            if found is not None:
                break
        if found is None:
            raise CommandError(f"No import batch {options['batch']}.")
        with org_context(found.organisation):
            batch = found
            try:
                summary = undo_batch(
                    batch, user=user_of(options.get("user")), reason=options["reason"]
                )
            except UndoRefused as refused:
                raise CommandError(" ".join(refused.messages)) from refused
        self.stdout.write(json.dumps(summary, indent=2, default=str))
