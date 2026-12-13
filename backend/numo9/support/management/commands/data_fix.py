"""``manage.py data_fix <ticket> --org <id> --dry-run | --apply`` (T-05H-T14).

Runs the data fix registered for the ticket (``numo9/support/datafixes``) on one organisation:
``--dry-run`` (the default) runs it in a transaction that is rolled back and prints the diff;
``--apply`` writes it — reversal / adjusting journals or audited field updates only, every audit
entry tagged ``ticket=``. A record of another organisation is refused (nothing written).
Needs the incident lead's go-ahead recorded on the ticket (docs/runbook/hypercare.md#fixes).
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.ledger.models import LedgerError
from numo9.support.datafix import DataFixError, run_fix
from numo9.tenancy.models import Organisation


class Command(BaseCommand):
    help = "Dry-run or apply the data fix of a support ticket on one organisation (T-05H-T14)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("ticket", help="Support request number (#1234)")
        parser.add_argument("--org", required=True, help="Organisation public id")
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--dry-run", action="store_true", help="Show the diff only (default)")
        mode.add_argument("--apply", action="store_true", help="Write the correction")

    def handle(self, *args: Any, **options: Any) -> None:
        organisation = Organisation.objects.filter(public_id=options["org"]).first()
        if organisation is None:
            raise CommandError(f"No organisation {options['org']}.")
        try:
            result = run_fix(options["ticket"], organisation, apply=bool(options["apply"]))
        except (DataFixError, LedgerError, ValidationError) as error:
            messages = getattr(error, "messages", None) or [str(error)]
            raise CommandError(" ".join(str(m) for m in messages)) from None
        self.stdout.write(result.render())
        if not result.applied:
            self.stdout.write("Nothing was written. Run again with --apply to make the change.")
