"""``manage.py run_bank_stub <installation id> [--account <id>] [--base-url URL]`` (W-02-T26).

Runs the Numo9 Bank reference stub against a running Numo9 through the public API (client
credentials of the installation → bank accounts → statement lines). Development and demo tool:
refused unless ``NUMO9_BANK_STUB_ENABLED`` is on.
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.companion_apps.bank_stub import HttpTransport, StubError, run
from numo9.companion_apps.models import AppInstallation


class Command(BaseCommand):
    help = "Run the Numo9 Bank reference stub for one installation (public API only)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("installation", help="Public id of the Numo9 Bank installation.")
        parser.add_argument("--account", default=None, help="Bank account public id.")
        parser.add_argument("--base-url", default=getattr(settings, "NUMO9_PUBLIC_BASE_URL", ""))

    def handle(self, *args: Any, **options: Any) -> None:
        if not getattr(settings, "NUMO9_BANK_STUB_ENABLED", False):
            raise CommandError("The Numo9 Bank stub is off (NUMO9_BANK_STUB_ENABLED).")
        if not options["base_url"]:
            raise CommandError("Give --base-url (the Numo9 server the stub calls).")
        installation = (
            AppInstallation._base_manager.select_related("oauth_application", "app")
            .filter(public_id=options["installation"], app__key="bank")
            .first()
        )
        if installation is None:
            raise CommandError("No Numo9 Bank installation with this id.")
        try:
            result = run(
                installation, HttpTransport(options["base_url"]), account_id=options["account"]
            )
        except StubError as error:
            raise CommandError(str(error)) from error
        self.stdout.write(
            f"{result['total']} lines sent: {result['new']} new, {result['duplicate']} duplicates"
        )
