"""``manage.py ledger_check [--org PUBLIC_ID]`` (D-05-T12): the receivables checks of
``numo9.sales.ledger_check`` — AR control = Σ open current revisions − credits, per customer and
in total, and trial balance = 0 — for each organisation; exits 1 with the failures listed when
any check disagrees."""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser


class Command(BaseCommand):
    help = "Check the AR control account against the invoices, credits and credit notes."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--org", help="One organisation's public id.")

    def handle(self, *args: Any, **options: Any) -> None:
        from numo9.sales.ledger_check import ledger_check
        from numo9.tenancy.models import Organisation

        orgs = Organisation.objects.order_by("pk")
        if options["org"]:
            orgs = orgs.filter(public_id=options["org"])
        failed = 0
        for org in orgs:
            failures = ledger_check(org)
            if failures:
                failed += 1
                for failure in failures:
                    self.stdout.write(
                        f"{org.public_id} {org.name}: {failure['check']} {failure['contact']} "
                        f"expected {failure['expected']}, ledger {failure['actual']}"
                    )
            else:
                self.stdout.write(f"{org.public_id} {org.name}: OK")
        if failed:
            raise CommandError(f"{failed} organisation(s) failed the ledger check.")
