"""``manage.py export_public_catalogue`` — the website's static fallback snapshot (Q-01-T07).

Writes the public catalogue (``GET /api/public/v1/catalogue/``, Q-01-T06) in both website
languages to one JSON file, the shape the website's build reads
(``frontend/src/web/catalogue/snapshot.json``):

    {"snapshot_version": 1, "generated_at": "…", "en": {…catalogue in en-CA…}, "fr": {…fr-CA…}}

The website shows this snapshot — with "Prices as of <as_of>" — whenever the live API can't be
reached. At build time the frontend's ``scripts/web-catalogue-snapshot.mjs`` fetches the same body
from a running backend; this command produces it straight from the database (CI, Docker builds
with database access, or to refresh the committed snapshot):

    python manage.py export_public_catalogue --out ../frontend/src/web/catalogue/snapshot.json
    python manage.py export_public_catalogue            # to stdout
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandParser
from django.core.serializers.json import DjangoJSONEncoder
from django.utils import timezone, translation

from numo9.packages.catalogue_public import catalogue_snapshot

#: Website URL prefix → backend language.
LANGUAGES = {"en": "en-ca", "fr": "fr-ca"}
SNAPSHOT_VERSION = 1


def build_snapshot() -> dict[str, Any]:
    snapshot: dict[str, Any] = {
        "snapshot_version": SNAPSHOT_VERSION,
        "generated_at": timezone.now().isoformat(timespec="seconds"),
    }
    for segment, language in LANGUAGES.items():
        with translation.override(language):
            snapshot[segment] = catalogue_snapshot()
    return snapshot


class Command(BaseCommand):
    help = "Write the public catalogue (both languages) as the website's fallback snapshot."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--out", help="File to write (default: standard output)")

    def handle(self, *args: Any, **options: Any) -> None:
        text = json.dumps(build_snapshot(), cls=DjangoJSONEncoder, ensure_ascii=False, indent=2)
        if options["out"]:
            path = Path(options["out"])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text + "\n", encoding="utf-8")
            self.stderr.write(f"export_public_catalogue: wrote {path}")
        else:
            self.stdout.write(text)
