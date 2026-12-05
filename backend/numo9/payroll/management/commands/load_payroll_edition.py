"""``manage.py load_payroll_edition`` — load (and optionally activate) edition files (N-12-T11).

    manage.py load_payroll_edition edition-2026-01.json edition-2026-07.json --activate
    manage.py load_payroll_edition edition.xlsx --dry-run          # parse + validate only
    manage.py load_payroll_edition edition.xlsx --activate --effective-from 2026-07-15
    manage.py load_payroll_edition --seed --activate   # the seeded 2026 editions (N-12-T12)

Each file goes through the same path as an upload (N-12-T04…T08): parse → duplicate guard →
draft with its figures → semantic validation → (``--activate``) activation. Files are loaded in
the order given; activate them in date order. A file already loaded (same SHA-256) is skipped
and reported, so CI can run the command on every start; with ``--activate`` an already-loaded
edition that is still only validated is activated. The activation has no person (the system):
the uploader ≠ activator rule applies to people only (ADR-0015). Any parse or validation error
prints the row-level report and fails the command (exit status 1) after rolling back that file.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from numo9.payroll.activation import activate_edition
from numo9.payroll.editions import checksum_of, upload_edition
from numo9.payroll.models import EditionStatus, PayrollEdition
from numo9.payroll.parser import RowError, parse_edition
from numo9.payroll.seed import SEED_FILES
from numo9.payroll.validators import validate_document


class Command(BaseCommand):
    help = "Load payroll edition files (XLSX/CSV/JSON), validate them and optionally activate."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("files", nargs="*", help="Edition files, in date order.")
        parser.add_argument(
            "--seed",
            action="store_true",
            help="Load the seeded 2026 January and July editions (unconfirmed figures).",
        )
        parser.add_argument("--activate", action="store_true", help="Activate after loading.")
        parser.add_argument(
            "--effective-from",
            type=dt.date.fromisoformat,
            help="Activation date (YYYY-MM-DD); default: the edition's effective_from.",
        )
        parser.add_argument(
            "--dry-run", action="store_true", help="Parse and validate only; store nothing."
        )

    def handle(self, *args: Any, **options: Any) -> None:
        failed = False
        names = [*options["files"], *((str(p) for p in SEED_FILES) if options["seed"] else ())]
        if not names:
            raise CommandError("Name at least one edition file, or use --seed.")
        for name in names:
            path = Path(name)
            if not path.is_file():
                raise CommandError(f"{name}: no such file.")
            data = path.read_bytes()
            if options["dry_run"]:
                failed |= not self._dry_run(data, path.name)
                continue
            failed |= not self._load(data, path.name, options)
        if failed:
            raise CommandError("Some editions were not loaded: see the report above.")

    def _report(self, name: str, errors: list[RowError]) -> None:
        for e in errors:
            where = ":".join(str(x) for x in (e.sheet, e.row, e.field) if x not in ("", None))
            self.stderr.write(f"{name}: {where or 'file'}: {e.message} [{e.code}]")

    def _dry_run(self, data: bytes, name: str) -> bool:
        parsed = parse_edition(data, name)
        errors = parsed.errors or (validate_document(parsed.document) if parsed.document else [])
        if errors:
            self._report(name, errors)
            return False
        assert parsed.document is not None  # noqa: S101 — no errors means a document
        self.stdout.write(f"{name}: {parsed.document.metadata.edition_name} is valid (dry run).")
        return True

    def _load(self, data: bytes, name: str, options: dict[str, Any]) -> bool:
        existing = PayrollEdition._base_manager.filter(checksum=checksum_of(data)).first()
        if existing is not None:
            self.stdout.write(
                f"{name}: already loaded as {existing.name} ({existing.status}); skipped."
            )
            if options["activate"] and existing.status == EditionStatus.VALIDATED:
                activate_edition(existing, options["effective_from"])
                self.stdout.write(f"{name}: {existing.name} activated.")
            return True
        with transaction.atomic():
            result = upload_edition(data, name)
            if result.edition is None or result.errors:
                self._report(name, result.errors)
                transaction.set_rollback(True)
                return False
            edition = result.edition
            if options["activate"]:
                activate_edition(edition, options["effective_from"])
        self.stdout.write(
            f"{name}: {edition.name} loaded ({edition.status}, from {edition.effective_from})."
        )
        return True
