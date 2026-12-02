"""Helpers for the depreciation-template tests (I-04): the representative "client furniture"
template (docs/specs/depreciation-templates.md §5) and versions built directly."""

from __future__ import annotations

import datetime as dt
import io
from decimal import Decimal
from pathlib import Path
from typing import Any

from django.utils import timezone

FIXTURES = Path(__file__).parent / "fixtures" / "compliance" / "depreciation_templates"
CLASSES_CSV = FIXTURES / "client_furniture_classes.csv"
EXAMPLE_CSV = FIXTURES / "client_furniture_example.csv"

#: The worked example of the client furniture template, as stored on a version.
FURNITURE_EXAMPLE: dict[str, Any] = {
    "category": "furniture",
    "cost": "10000.00",
    "in_service_date": "2026-07-01",
    "fiscal_year_end": "12-31",
    "years": [
        {"year": 2026, "charge": "1000.00", "closing_nbv": "9000.00"},
        {"year": 2027, "charge": "1800.00", "closing_nbv": "7200.00"},
        {"year": 2028, "charge": "1440.00", "closing_nbv": "5760.00"},
    ],
}

#: (category, method, rate, life, cca class) of a short furniture template.
FURNITURE_ROWS: tuple[tuple[str, str, str | None, int | None, str], ...] = (
    ("furniture", "db", "20", None, "8"),
    ("leasehold", "sl", None, 60, "13"),
)


def template_for(owner: Any) -> Any:
    """The (new) depreciation template of an organisation or a practice."""
    from numo9.assets.models import DepreciationTemplate, TemplateScope
    from numo9.tenancy.models import Organisation

    if isinstance(owner, Organisation):
        found, _ = DepreciationTemplate.objects.get_or_create(
            organisation=owner, defaults={"scope": TemplateScope.ORGANISATION}
        )
    else:
        found, _ = DepreciationTemplate.objects.get_or_create(
            practice=owner, defaults={"scope": TemplateScope.PRACTICE}
        )
    return found


def version(
    owner: Any,
    tax_year: int = 2026,
    *,
    rows: tuple[tuple[str, str, str | None, int | None, str], ...] = FURNITURE_ROWS,
    published: bool = False,
    example: dict[str, Any] | None = None,
) -> Any:
    """A template version with ``rows`` (draft, or published directly — no self-test)."""
    from numo9.assets.models import TemplateRow, TemplateStatus, TemplateVersion

    template = template_for(owner)
    number = (
        template.versions.order_by("-number").values_list("number", flat=True).first() or 0
    ) + 1
    found = TemplateVersion.objects.create(
        template=template,
        number=number,
        tax_year=tax_year,
        example=example if example is not None else FURNITURE_EXAMPLE,
    )
    for index, (category, method, rate, life, cca) in enumerate(rows, start=2):
        TemplateRow.objects.create(
            version=found,
            row_number=index,
            category=category,
            book_method=method,
            rate=Decimal(rate) if rate else None,
            life_months=life,
            cca_class_no=cca,
            half_year_rule=None,
        )
    if published:
        found.status = TemplateStatus.PUBLISHED
        found.published_at = timezone.now()
        found.save()
    return found


def classes_bytes() -> bytes:
    return CLASSES_CSV.read_bytes()


def example_bytes() -> bytes:
    return EXAMPLE_CSV.read_bytes()


def furniture_xlsx() -> bytes:
    """The client furniture template as one XLSX: the classes sheet and a "Worked example"
    sheet, built from the two CSV fixtures."""
    import csv

    from openpyxl import Workbook

    book = Workbook()
    classes = book.active
    classes.title = "Classes"
    for row in csv.reader(io.StringIO(CLASSES_CSV.read_text(encoding="utf-8"))):
        classes.append(row)
    example = book.create_sheet("Worked example")
    for row in csv.reader(io.StringIO(EXAMPLE_CSV.read_text(encoding="utf-8"))):
        example.append(row)
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def day(text: str) -> dt.date:
    return dt.date.fromisoformat(text)
