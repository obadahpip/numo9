"""``manage.py seed_smoke_org --email smoke@<domain>`` — the production smoke organisation
(T-05-T19).

The password is read from the ``SMOKE_PASSWORD`` environment variable (never an argument). Prints
the organisation's public id for the suite's ``SMOKE_ORG``. See ``numo9.golive.smoke``.
"""

from __future__ import annotations

import os
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.golive.smoke import SmokeSetupRefused, ensure_smoke_organisation


class Command(BaseCommand):
    help = "Create or repair the dedicated organisation of the production smoke suite."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--email", required=True, help="The smoke user's email")

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            result = ensure_smoke_organisation(
                options["email"], os.environ.get("SMOKE_PASSWORD") or None
            )
        except SmokeSetupRefused as error:
            raise CommandError(str(error)) from error
        verb = "created" if result.created else "ready"
        self.stdout.write(
            f"Smoke organisation {verb}: SMOKE_ORG={result.organisation.public_id} "
            f"(user {result.user.email}, role admin)"
        )
