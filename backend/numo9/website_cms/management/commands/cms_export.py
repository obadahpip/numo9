"""``manage.py cms_export [--output file.json]`` — the CMS content as numo9-cms JSON (Q-03-T12)."""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from numo9.website_cms.transfer import export_data


class Command(BaseCommand):
    help = "Export the website CMS content (pages, FAQ, blog) as numo9-cms JSON."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--output", "-o", default="-", help="File to write ('-' = stdout).")

    def handle(self, *args: Any, **options: Any) -> None:
        text = json.dumps(export_data(), indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        if options["output"] == "-":
            self.stdout.write(text, ending="")
        else:
            with open(options["output"], "w", encoding="utf-8") as handle:
                handle.write(text)
            self.stderr.write(f"Written to {options['output']}.")
