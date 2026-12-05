"""``manage.py payroll_edition_template`` — write the blank payroll edition template (N-12-T01).

manage.py payroll_edition_template --xlsx edition-template.xlsx
manage.py payroll_edition_template --schema edition-template.schema.json
manage.py payroll_edition_template --check   # the committed schema is up to date (CI)
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.payroll.edition_template import SCHEMA_PATH, build_template_workbook, schema_text


class Command(BaseCommand):
    help = "Write the blank payroll edition template (XLSX) and/or its JSON schema."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--xlsx", help="Write the blank XLSX template to this path.")
        parser.add_argument("--schema", help="Write the JSON schema to this path.")
        parser.add_argument(
            "--check",
            action="store_true",
            help="Fail when the committed schema differs from the template definition.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if options["check"]:
            if SCHEMA_PATH.read_text(encoding="utf-8") != schema_text():
                raise CommandError(
                    f"{SCHEMA_PATH.name} is out of date: run "
                    f"manage.py payroll_edition_template --schema {SCHEMA_PATH}"
                )
            self.stdout.write("Payroll edition schema is up to date.")
        if options["xlsx"]:
            Path(options["xlsx"]).write_bytes(build_template_workbook())
            self.stdout.write(f"Template written to {options['xlsx']}.")
        if options["schema"]:
            Path(options["schema"]).write_text(schema_text(), encoding="utf-8")
            self.stdout.write(f"Schema written to {options['schema']}.")
