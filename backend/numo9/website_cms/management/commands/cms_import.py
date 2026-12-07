"""``manage.py cms_import [file.json]`` — load numo9-cms JSON into the CMS (Q-03-T12).

Without a file it imports the initial page set shipped with the app
(``numo9/website_cms/seed/initial_pages.json``: original placeholder copy marked for client
review). Pages go through the editing services (validated, sanitised, a revision only when the
content changed); one transaction — an invalid page and nothing is imported.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.website_cms.transfer import ImportRefused, import_data

SEED = Path(__file__).resolve().parents[2] / "seed" / "initial_pages.json"


class Command(BaseCommand):
    help = "Import numo9-cms JSON (default: the initial website page set)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("file", nargs="?", default=str(SEED), help="numo9-cms JSON file.")
        parser.add_argument("--note", default="", help="Note on the revisions written (history).")

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            with open(options["file"], encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as failure:
            raise CommandError(f"Can't read {options['file']}: {failure}") from failure
        try:
            seed = Path(options["file"]).resolve() == SEED
            note = options["note"] or (
                "Initial page set: placeholder copy for client review" if seed else "Imported"
            )
            report = import_data(data, note=note)
        except ImportRefused as refused:
            raise CommandError(f"Nothing imported. {refused}") from refused
        self.stdout.write(report.summary())
