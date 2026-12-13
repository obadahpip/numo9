"""``manage.py integrity_check`` — the nightly integrity check suite on demand (T-05H-T13).

    python manage.py integrity_check                      # every organisation, every check
    python manage.py integrity_check --org <public id> --check trial_balance --check loan_schedule

Stores the run (Console › Support › Nightly integrity, ``numo9_integrity_failures``) and prints
one line per failing result; exit 1 when any check failed or could not run.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.support.integrity import CHECKS, ERROR, FAILED, run_all
from numo9.tenancy.models import Organisation


class Command(BaseCommand):
    help = "Run the integrity check suite (T-05H-T13); exit 1 on any failing check."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--org", action="append", default=[], help="Organisation public id")
        parser.add_argument("--check", action="append", default=[], choices=sorted(CHECKS))

    def handle(self, *args: Any, **options: Any) -> None:
        organisations = None
        if options["org"]:
            organisations = list(Organisation.objects.filter(public_id__in=options["org"]))
            if len(organisations) != len(set(options["org"])):
                raise CommandError("Unknown organisation id.")
        run = run_all(organisations, options["check"] or None)
        for row in run.results:
            if row["status"] in (FAILED, ERROR):
                self.stdout.write(
                    f"{row['status'].upper():<7} {row['check']:<20} {row['org_name']} "
                    f"({row['org']}) difference {row['difference']}"
                )
        self.stdout.write(
            f"integrity run {run.pk}: {run.organisations} organisation(s), "
            f"{run.failures} failing result(s)"
        )
        if run.failures:
            raise CommandError(f"{run.failures} integrity check(s) failing")
