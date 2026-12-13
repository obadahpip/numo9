"""``manage.py register_companion_app manifest.json [--draft]`` (W-02-T06).

Registers a Numo9-owned companion app from its manifest through the registration service
(``numo9.companion_apps.registry``): the app on first registration, a version holding the
manifest, approved at once unless ``--draft`` (approve it later in Console › Companion apps).
Every problem of the manifest is printed with its field; nothing is stored when one is found.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.companion_apps.manifest import ManifestInvalid
from numo9.companion_apps.registry import register


class Command(BaseCommand):
    help = "Register a Numo9-owned companion app from its manifest (JSON)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("manifest", help="Path of the manifest JSON file.")
        parser.add_argument(
            "--draft", action="store_true", help="Leave the version as a draft (not approved)."
        )

    def handle(self, *args: Any, **options: Any) -> None:
        path = Path(options["manifest"])
        if not path.is_file():
            raise CommandError(f"No manifest at {path}.")
        try:
            version = register(path.read_bytes(), approve=not options["draft"])
        except ManifestInvalid as invalid:
            lines = [f"  {p.field or 'manifest'}: {p.message} [{p.code}]" for p in invalid.problems]
            raise CommandError("The manifest was refused:\n" + "\n".join(lines)) from invalid
        self.stdout.write(
            self.style.SUCCESS(
                f"{version.app.key} {version.version}: {version.status} "
                f"(app {version.app.status}, product {version.app.product_code})"
            )
        )
