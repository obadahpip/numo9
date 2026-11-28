"""``manage.py validate_cpa005`` — check EFT files against the CPA Standard 005 layout (E-06-T05).

Prints ``OK <file>`` for a valid file, or every problem (record, field, what is wrong — see
``numo9.purchases.cpa005_validate``). Exit code 1 when any file is malformed or can't be read.

    python manage.py validate_cpa005 CPA005-20260625-0001.txt
    python manage.py validate_cpa005 a.txt b.txt --quiet      # only problems and the summary
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.purchases.cpa005_validate import validate


class Command(BaseCommand):
    help = "Validate CPA 005 EFT files; exit 1 if any is malformed."
    requires_system_checks: list[str] = []  # noqa: RUF012 — Django's attribute

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("files", nargs="+", help="CPA 005 files to check")
        parser.add_argument("--quiet", action="store_true", help="Print only problems")

    def handle(self, *args: Any, **options: Any) -> None:
        bad = 0
        for name in options["files"]:
            try:
                content = Path(name).read_bytes()
            except OSError as error:
                self.stderr.write(f"ERROR {name}: {error.strerror}")
                bad += 1
                continue
            problems = validate(content)
            if problems:
                bad += 1
                self.stdout.write(f"INVALID {name}: {len(problems)} problem(s)")
                for problem in problems:
                    self.stdout.write(f"  {problem}")
            elif not options["quiet"]:
                self.stdout.write(f"OK {name}")
        summary = f"{len(options['files'])} file(s), {bad} invalid"
        if bad:
            raise CommandError(summary)
        self.stdout.write(summary)
