"""``manage.py seed_practice_services --starter`` — add the starter services (O-01-T09).

    manage.py seed_practice_services --starter --practice <public id> [--language fr-ca]
    manage.py seed_practice_services --starter --all

Adds the five Canadian starter services (``numo9.practice.starter``) a practice doesn't have yet;
idempotent — running it again creates nothing. ``--all`` seeds every practice.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.practice.starter import add_starter_set
from numo9.tenancy.models import Practice


class Command(BaseCommand):
    help = "Add the starter set of practice services (idempotent)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--starter", action="store_true", help="Add the starter set.")
        parser.add_argument("--practice", help="Public id of the practice.")
        parser.add_argument("--all", action="store_true", help="Every practice.")
        parser.add_argument("--language", default="en-ca", help="en-ca (default) or fr-ca.")

    def handle(self, *args: Any, **options: Any) -> None:
        if not options["starter"]:
            raise CommandError("Say what to seed: --starter.")
        if options["all"]:
            practices = list(Practice.objects.order_by("pk"))
        elif options["practice"]:
            practices = list(Practice.objects.filter(public_id=options["practice"]))
            if not practices:
                raise CommandError(f"No practice {options['practice']}.")
        else:
            raise CommandError("Give --practice <public id> or --all.")
        total = 0
        for practice in practices:
            created = add_starter_set(practice, language=options["language"])
            total += len(created)
            self.stdout.write(f"{practice.name}: {len(created)} services added.")
        self.stdout.write(f"{total} services added.")
