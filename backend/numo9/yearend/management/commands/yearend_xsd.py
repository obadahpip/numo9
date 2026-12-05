"""``manage.py yearend_xsd`` — the CRA XML schema bundle of a tax year (N-08-T02).

    manage.py yearend_xsd 2026                       # what the manifest says (package, status)
    manage.py yearend_xsd 2026 --install xmlschm1-27-1.zip [--root layout.xsd]
    manage.py yearend_xsd 2026 --check               # files present, checksums, schema compiles

``--install`` extracts only the official package's ``.xsd`` files into
``numo9/yearend/xsd/<tax year>/`` and records them (SHA-256, size, root) in the manifest, then
compiles the set with ``xmlschema``. ``--check`` exits with status 1 when the bundle is not
installed, a file is missing or changed, or the schema does not compile.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.yearend import xsd


class Command(BaseCommand):
    help = "Show, install or check the CRA XML schema bundle of a tax year."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("tax_year", type=int)
        parser.add_argument("--install", metavar="ZIP", help="The official CRA package (zip).")
        parser.add_argument("--root", default="", help="Root schema file when there are several.")
        parser.add_argument("--check", action="store_true", help="Verify and compile the bundle.")

    def handle(self, *args: Any, **options: Any) -> None:
        year: int = options["tax_year"]
        try:
            manifest = xsd.read_manifest(year)
        except xsd.SchemaBundleMissing as error:
            raise CommandError(str(error)) from error
        if options["install"]:
            path = Path(options["install"])
            if not path.is_file():
                raise CommandError(f"{path} is not a file.")
            try:
                manifest = xsd.install_bundle(year, path.read_bytes(), root=options["root"])
            except xsd.SchemaBundleRefused as error:
                raise CommandError(str(error)) from error
            self.stdout.write(
                f"Installed {len(manifest.files)} schema files for {year} (root {manifest.root})."
            )
            options["check"] = True
        package = manifest.package
        self.stdout.write(
            f"Tax year {year}: {package.get('file')} version {package.get('version')} — "
            f"{manifest.status}. Source: {manifest.download_url}"
        )
        if not options["check"]:
            return
        try:
            xsd.load_schema(year)
        except xsd.SchemaBundleMissing as error:
            raise CommandError(str(error)) from error
        except Exception as error:  # a schema that does not compile
            raise CommandError(f"The {year} schemas do not compile: {error}") from error
        self.stdout.write(self.style.SUCCESS(f"The {year} CRA schemas load."))
