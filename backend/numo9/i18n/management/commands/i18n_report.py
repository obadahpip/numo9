"""``manage.py i18n_report`` — fr-CA completeness per surface (X-01-T22, ADR-0021).

    python manage.py i18n_report                         # Markdown on stdout
    python manage.py i18n_report --format json
    python manage.py i18n_report --json-out r.json --md-out r.md --fail-on-missing

Six surfaces — backend, frontend, emails, PDFs, CMS, mobile — each with total / missing /
needs_review / translated / approved and the first missing keys (backend/tools/i18n_report.py).
Unlike the CI script, the CMS surface is read from this database (pages, blog articles, FAQ
items, media alt texts), not from the seed file. Used at the phase exit (0 missing everywhere).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from tools import i18n_report


class Command(BaseCommand):
    help = "French (fr-CA) translation report per surface (JSON or Markdown)."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--format", choices=["md", "json"], default="md")
        parser.add_argument("--surface", action="append", choices=i18n_report.SURFACES)
        parser.add_argument("--json-out", type=Path)
        parser.add_argument("--md-out", type=Path)
        parser.add_argument(
            "--cms-seed", action="store_true", help="count the CMS seed file, not the database"
        )
        parser.add_argument("--fail-on-missing", action="store_true")

    def handle(self, *args: Any, **options: Any) -> None:
        cms_data, cms_source = None, "seed"
        if not options["cms_seed"]:
            from numo9.website_cms.transfer import export_data

            cms_data, cms_source = export_data(), "database"
        reports = i18n_report.build_report(
            options["surface"] or i18n_report.SURFACES, cms_data=cms_data, cms_source=cms_source
        )
        as_json, as_markdown = i18n_report.to_json(reports), i18n_report.to_markdown(reports)
        if options["json_out"]:
            options["json_out"].write_text(as_json, encoding="utf-8")
        if options["md_out"]:
            options["md_out"].write_text(as_markdown, encoding="utf-8")
        self.stdout.write(as_json if options["format"] == "json" else as_markdown)
        missing = sum(r.missing for r in reports)
        if options["fail_on_missing"] and missing:
            raise CommandError(f"{missing} key(s) without French (fr-CA)")
