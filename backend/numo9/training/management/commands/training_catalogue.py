"""``manage.py training_catalogue [--check]`` — the training library catalogue (T-03-T15).

Regenerates ``numo9/training/catalogue.json`` from ``docs/training`` (sessions, chapters with
start times, roles); ``--check`` (CI) fails when the committed file differs.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.training.catalogue import CATALOGUE, render


class Command(BaseCommand):
    help = "Generate (or --check) the training library catalogue from docs/training."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--check", action="store_true")

    def handle(self, *args: Any, **options: Any) -> None:
        text = render()
        if options["check"]:
            current = CATALOGUE.read_text(encoding="utf-8") if CATALOGUE.exists() else ""
            if current != text:
                raise CommandError(
                    "numo9/training/catalogue.json is out of date: run "
                    "`python manage.py training_catalogue`."
                )
            self.stdout.write("Training catalogue is up to date.")
            return
        CATALOGUE.write_text(text, encoding="utf-8")
        self.stdout.write(f"wrote {CATALOGUE}")
