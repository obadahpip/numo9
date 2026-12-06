"""``manage.py validate_slips <tax year>`` — validate the year-end XML returns against the CRA
schema bundle of the tax year (N-08-T15).

    manage.py validate_slips 2026                    # every organisation with a 2026 slip year
    manage.py validate_slips 2026 --org <uuid> --type t4
    manage.py validate_slips 2026 --schema other.xsd # another schema (tests, a CRA draft)

For each organisation and slip type the latest stored filing is validated (and its result saved);
a slip type with slips but no filing yet is written on the fly (original return, not saved). Each
problem is printed with its slip, holder and box. Exit status: 0 when everything is valid, 1 when
a return is invalid — and 1, with the download instruction, when the official CRA bundle of the
year is not installed (nothing is validated against an invented schema).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.tenancy.context import org_context
from numo9.yearend import xsd
from numo9.yearend.models import ReportType, Slip, SlipFiling, SlipType, SlipYear
from numo9.yearend.validation import ValidationReport, validate_filing, validate_xml
from numo9.yearend.xmlwriter import build_return, holder_name


class Command(BaseCommand):
    help = "Validate the year-end XML returns (T4, T4A, T5) against the CRA schema of the year."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("tax_year", type=int)
        parser.add_argument("--org", default="", help="Organisation public id (default: all).")
        parser.add_argument("--type", default="", choices=["", *SlipType.values])
        parser.add_argument("--schema", default="", help="Validate against this XSD instead.")

    def _schema(self, year: int, path: str) -> tuple[Any, str]:
        if path:
            import xmlschema

            return xmlschema.XMLSchema(path), Path(path).name[:20]
        try:
            schema = xsd.load_schema(year)
        except xsd.SchemaBundleMissing as error:
            raise CommandError(
                f"Can't validate the {year} returns: the official CRA schema bundle is not "
                f"installed. {error}"
            ) from error
        return schema, str(xsd.read_manifest(year).package.get("version", ""))

    def handle(self, *args: Any, **options: Any) -> None:
        year: int = options["tax_year"]
        schema, version = self._schema(year, options["schema"])
        years = SlipYear._base_manager.filter(tax_year=year, deleted_at__isnull=True)
        if options["org"]:
            years = years.filter(organisation__public_id=options["org"])
        types = [options["type"]] if options["type"] else list(SlipType.values)
        invalid = checked = 0
        for slip_year in years.select_related("organisation"):
            with org_context(slip_year.organisation):
                for slip_type in types:
                    report = self._validate(slip_year, slip_type, schema, version)
                    if report is None:
                        continue
                    checked += 1
                    label = f"{slip_year.organisation.name} — {SlipType(slip_type).label} {year}"
                    if report.valid:
                        self.stdout.write(f"{label}: valid")
                        continue
                    invalid += 1
                    self.stdout.write(f"{label}: {len(report.issues)} problem(s)")
                    for issue in report.issues:
                        self.stdout.write(f"  - {issue.message}")
        self.stdout.write(f"Checked {checked} return(s), {invalid} invalid (schema {version}).")
        if invalid:
            raise CommandError(f"{invalid} return(s) don't validate against the schema.")

    def _validate(
        self, slip_year: SlipYear, slip_type: str, schema: Any, version: str
    ) -> ValidationReport | None:
        filing = (
            SlipFiling.objects.filter(
                slip_year=slip_year, slip_type=slip_type, deleted_at__isnull=True
            )
            .order_by("-created_at")
            .first()
        )
        if filing is not None:
            return validate_filing(filing, schema=schema, version=version)
        if not Slip.objects.filter(
            slip_year=slip_year, slip_type=slip_type, deleted_at__isnull=True
        ).exists():
            return None
        built = build_return(slip_year, slip_type, ReportType.ORIGINAL)
        slips = [
            {"id": str(s.public_id), "holder": s.holder_key, "report_type": s.report_type_code}
            for s in built.slips
        ]
        names = {str(s.public_id): holder_name(s) for s in built.slips}
        return validate_xml(
            built.xml, slip_year.tax_year, slips=slips, names=names, schema=schema, version=version
        )
