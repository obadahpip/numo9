"""``manage.py import_xero --org <id|name> --dir <folder> [--conversion-date YYYY-MM-DD]
[--dry-run] [--accept-suggestions] [--user <email>]`` (T-01-T51): an operator-run migration —
the folder's exports through the wizard's steps (``numo9.xero_import.operator``)."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.xero_import.operator import import_directory

from ._common import organisation_of, user_of


class Command(BaseCommand):
    help = "Import an organisation's Xero exports from a folder (dry run first)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--org", required=True, help="Organisation public id or name.")
        parser.add_argument("--dir", required=True, help="Folder with the exported files.")
        parser.add_argument("--conversion-date", help="YYYY-MM-DD, for a new import.")
        parser.add_argument("--dry-run", action="store_true", help="Stop after the dry run.")
        parser.add_argument(
            "--accept-suggestions",
            action="store_true",
            help="Accept every pending mapping decision (reviewed with the client beforehand).",
        )
        parser.add_argument("--user", help="E-mail of the person the import is attributed to.")

    def handle(self, *args: Any, **options: Any) -> None:
        directory = Path(options["dir"])
        if not directory.is_dir():
            raise CommandError(f"{directory} isn't a folder.")
        day = (
            dt.date.fromisoformat(options["conversion_date"])
            if options.get("conversion_date")
            else None
        )
        try:
            summary = import_directory(
                organisation_of(options["org"]),
                directory,
                conversion_date=day,
                user=user_of(options.get("user")),
                dry_run=options["dry_run"],
                accept_suggestions=options["accept_suggestions"],
            )
        except ValueError as error:
            raise CommandError(str(error)) from error
        self.stdout.write(json.dumps(summary, indent=2, default=str))
        if not summary["dry_run"]["can_import"]:
            raise CommandError("The dry run has rejects: fix them before importing.")
