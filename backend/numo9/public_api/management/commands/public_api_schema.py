"""``manage.py public_api_schema [--out FILE]`` — the public API's OpenAPI 3.1 document (W-01-T30).

Writes the same document ``GET /api/public/v1/openapi.json`` serves (stdout by default), for the
Spectral lint (``.spectral.yaml``), the typed clients and the collection (T33)::

    python manage.py public_api_schema --out /tmp/openapi.json
    pnpm dlx @stoplight/spectral-cli@6.15.0 lint /tmp/openapi.json --ruleset .spectral.yaml \\
        --fail-severity warn
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from numo9.public_api.openapi import public_schema


class Command(BaseCommand):
    help = "Write the public API's OpenAPI 3.1 document."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--out", help="File to write (default: stdout)")

    def handle(self, *args: Any, **options: Any) -> None:
        text = json.dumps(public_schema(), indent=2, ensure_ascii=False, default=str) + "\n"
        if options.get("out"):
            Path(options["out"]).write_text(text, encoding="utf-8")
            self.stdout.write(f"wrote {options['out']}")
        else:
            self.stdout.write(text)
