"""``manage.py statutory_diff --edition <file>`` — what a statutory edition changes (T-05H-T32).

    python manage.py statutory_diff --edition data/2027-Q1/edition.json [--json]

Compares the edition's payroll tables, sales-tax components, CCA classes and corporate rates
with the data in force on its effective date and prints every changed, added or removed value
(the human-readable diff the client confirms, Agreement 9.1(c)). Read-only.
"""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.support.statutory import StatutoryEditionError, load_edition, render, statutory_diff


class Command(BaseCommand):
    help = "Diff a statutory edition file against the data in force on its effective date."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--edition", required=True, help="Statutory edition JSON file")
        parser.add_argument("--json", action="store_true", help="Machine-readable output")

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            edition = load_edition(options["edition"])
        except StatutoryEditionError as error:
            raise CommandError(str(error)) from None
        entries = statutory_diff(edition)
        if options["json"]:
            self.stdout.write(
                json.dumps(
                    {
                        "edition": edition.name,
                        "effective": edition.effective.isoformat(),
                        "changes": [entry.as_dict() for entry in entries],
                    },
                    indent=2,
                )
            )
        else:
            self.stdout.write(render(edition, entries))
