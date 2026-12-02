"""Depreciation template validation (I-04-T04): staging rows → typed rows and a row-level report.

``validate_template(parsed, tax_year)`` checks every staging row of a ``ParsedTemplate``
(I-04-T03) against the schema (``docs/specs/depreciation-templates.md`` §3–4) and returns a
``TemplateReport``:

- ``rows`` — the valid rows as ``RowData`` (Decimal rate and residual, int life, method and
  convention choices, the category folded to a default asset-type key when it names one:
  ``Furniture and fixtures`` → ``furniture``);
- ``example`` — the worked example as a ``WorkedExample`` (None when the file has none);
- ``errors`` — every problem as a ``CellError``: the sheet, the file's **row number**, the
  file's **column header**, the field, a stable code and a message that says what to do. A row
  with an error is left out of ``rows``;
- ``problems`` — the parser's file-level problems (mapping, no classes).

Rules (codes ``assets.templates.…``): a category on every row and once only (case ignored, names
and keys folded together: ``duplicate_category``); a known method; declining balance with a rate
above 0 % and up to 100 % and no life, straight-line with a life of 1 … 1,200 months and no rate;
full month / half month; residual 0 ≤ x < 100 %; a CCA class that exists and is in force during
the tax year (``cca_class``: an unknown class is refused); yes / no for the half-year rule. The
example needs a category of the template, a cost above zero, an in-service date, a fiscal year end
(``MM-DD`` or a date, default 12-31) and consecutive fiscal years with amounts.

``TemplateReport.errors_xlsx()`` — the errors as an XLSX workbook (sheet, row, column, value,
reason): the review step's "Download errors".
"""

from __future__ import annotations

import datetime as dt
import io
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from django.db.models import Q
from django.utils.translation import gettext as _

from .defaults import DEFAULT_TYPES
from .models import MAX_USEFUL_LIFE_MONTHS, CCAClass, Convention, DepreciationMethod
from .template_parser import ParsedTemplate, Problem, StagingRow

CENT = Decimal("0.01")
HUNDRED = Decimal("100")
YES = frozenset({"yes", "y", "true", "1", "oui", "o", "vrai"})
NO = frozenset({"no", "n", "false", "0", "non", "faux"})
METHODS = {
    "sl": DepreciationMethod.STRAIGHT_LINE,
    "straight-line": DepreciationMethod.STRAIGHT_LINE,
    "straight line": DepreciationMethod.STRAIGHT_LINE,
    "linéaire": DepreciationMethod.STRAIGHT_LINE,
    "lineaire": DepreciationMethod.STRAIGHT_LINE,
    "db": DepreciationMethod.DECLINING_BALANCE,
    "declining balance": DepreciationMethod.DECLINING_BALANCE,
    "declining-balance": DepreciationMethod.DECLINING_BALANCE,
    "diminishing value": DepreciationMethod.DECLINING_BALANCE,
    "dégressif": DepreciationMethod.DECLINING_BALANCE,
    "degressif": DepreciationMethod.DECLINING_BALANCE,
}
CONVENTIONS = {
    "full month": Convention.FULL_MONTH,
    "full_month": Convention.FULL_MONTH,
    "mois complet": Convention.FULL_MONTH,
    "half month": Convention.HALF_MONTH,
    "half_month": Convention.HALF_MONTH,
    "demi-mois": Convention.HALF_MONTH,
}
DATE = re.compile(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:T.*)?$")
MONTH_DAY = re.compile(r"^(\d{1,2})[-/](\d{1,2})$")
#: Category text → default asset-type key (keys and English names, case ignored).
CATEGORY_KEYS: dict[str, str] = {
    **{d.key: d.key for d in DEFAULT_TYPES},
    **{d.name.casefold(): d.key for d in DEFAULT_TYPES},
}


def category_key(text: str) -> str:
    """``Furniture and fixtures`` / ``FURNITURE`` → ``furniture``; other text as it is."""
    cleaned = " ".join(text.split())
    return CATEGORY_KEYS.get(cleaned.casefold(), cleaned)


@dataclass(frozen=True)
class RowData:
    """A valid template row."""

    number: int
    category: str
    label: str
    book_method: str
    rate: Decimal | None
    life_months: int | None
    convention: str
    residual_pct: Decimal
    cca_class_no: str
    half_year_rule: bool | None


@dataclass(frozen=True)
class YearFigure:
    year: int
    charge: Decimal
    closing_nbv: Decimal


@dataclass(frozen=True)
class WorkedExample:
    """The example asset and the figures the client expects per fiscal year."""

    category: str
    cost: Decimal
    in_service_date: dt.date
    fiscal_year_end: tuple[int, int]
    years: tuple[YearFigure, ...]

    def as_json(self) -> dict[str, Any]:
        month, day = self.fiscal_year_end
        return {
            "category": self.category,
            "cost": f"{self.cost:.2f}",
            "in_service_date": self.in_service_date.isoformat(),
            "fiscal_year_end": f"{month:02d}-{day:02d}",
            "years": [
                {"year": y.year, "charge": f"{y.charge:.2f}", "closing_nbv": f"{y.closing_nbv:.2f}"}
                for y in self.years
            ],
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> WorkedExample:
        month, day = (int(part) for part in str(data.get("fiscal_year_end") or "12-31").split("-"))
        return cls(
            category=str(data["category"]),
            cost=Decimal(str(data["cost"])),
            in_service_date=dt.date.fromisoformat(str(data["in_service_date"])),
            fiscal_year_end=(month, day),
            years=tuple(
                YearFigure(
                    int(y["year"]), Decimal(str(y["charge"])), Decimal(str(y["closing_nbv"]))
                )
                for y in data.get("years") or []
            ),
        )


@dataclass(frozen=True)
class CellError:
    sheet: str  # "classes" or "example"
    row: int  # the file's row number (0 for the sheet as a whole)
    column: str  # the file's column header
    field: str
    code: str
    message: str
    value: str = ""

    def as_json(self) -> dict[str, Any]:
        return {
            "sheet": self.sheet,
            "row": self.row,
            "column": self.column,
            "field": self.field,
            "code": self.code,
            "message": self.message,
            "value": self.value,
        }


@dataclass
class TemplateReport:
    tax_year: int
    rows: list[RowData] = field(default_factory=list)
    example: WorkedExample | None = None
    errors: list[CellError] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)
    row_count: int = 0

    @property
    def ok(self) -> bool:
        return not self.errors and not self.problems and bool(self.rows)

    def row_for(self, category: str) -> RowData | None:
        key = category_key(category).casefold()
        return next((r for r in self.rows if r.category.casefold() == key), None)

    def errors_xlsx(self) -> bytes:
        """The problems and row errors as an XLSX workbook (the review step's download)."""
        from openpyxl import Workbook

        book = Workbook()
        sheet = book.active
        sheet.title = _("Errors")[:31]
        sheet.append([_("Sheet"), _("Row"), _("Column"), _("Value"), _("Reason")])
        names = {"classes": _("Classes"), "example": _("Worked example")}
        for problem in self.problems:
            sheet.append([names.get(problem.sheet, problem.sheet), "", "", "", problem.message])
        for error in self.errors:
            sheet.append(
                [
                    names.get(error.sheet, error.sheet),
                    error.row or "",
                    error.column,
                    error.value,
                    error.message,
                ]
            )
        for column, width in zip("ABCDE", (16, 8, 24, 24, 80), strict=True):
            sheet.column_dimensions[column].width = width
        buffer = io.BytesIO()
        book.save(buffer)
        return buffer.getvalue()


class _Row:
    """Collects one staging row's errors."""

    def __init__(self, report: TemplateReport, parsed: ParsedTemplate, row: StagingRow, sheet: str):
        self.report, self.parsed, self.row, self.sheet = report, parsed, row, sheet
        self.failed = False

    def fail(self, key: str, code: str, message: str) -> None:
        self.failed = True
        self.report.errors.append(
            CellError(
                sheet=self.sheet,
                row=self.row.number,
                column=self.parsed.header_of(key, example=self.sheet == "example"),
                field=key,
                code=f"assets.templates.{code}",
                message=message,
                value=self.row.get(key),
            )
        )


def _decimal(raw: str) -> Decimal | None:
    text = raw.replace("$", "").replace("%", "").replace(",", "").replace(" ", "")
    text = text.replace(" ", "").strip()
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def _date(raw: str) -> dt.date | None:
    found = DATE.match(raw.strip())
    if not found:
        return None
    try:
        return dt.date(int(found[1]), int(found[2]), int(found[3]))
    except ValueError:
        return None


def _month_day(raw: str) -> tuple[int, int] | None:
    text = raw.strip()
    if not text:
        return (12, 31)
    day = _date(text)
    if day is not None:
        return (day.month, day.day)
    found = MONTH_DAY.match(text)
    if not found:
        return None
    month, last = int(found[1]), int(found[2])
    try:
        dt.date(2024, month, last)  # a leap year: 02-29 is a valid year end
    except ValueError:
        return None
    return (month, last)


def classes_in_force(tax_year: int) -> set[str]:
    """CCA class numbers with a version in force on some day of the tax year."""
    first, last = dt.date(tax_year, 1, 1), dt.date(tax_year, 12, 31)
    return set(
        CCAClass.objects.filter(effective_from__lte=last)
        .filter(Q(effective_to__isnull=True) | Q(effective_to__gte=first))
        .values_list("class_no", flat=True)
    )


def _class_row(
    report: TemplateReport, parsed: ParsedTemplate, staging: StagingRow, known: set[str]
) -> RowData | None:
    row = _Row(report, parsed, staging, "classes")
    category = " ".join(staging.get("category").split())
    if not category:
        row.fail("category", "category_required", _("Enter the asset category."))
    elif len(category) > 120:
        row.fail("category", "category_length", _("Keep the category to 120 characters."))
    label = " ".join(staging.get("label").split())[:200]
    method = METHODS.get(staging.get("book_method").casefold())
    if method is None:
        row.fail(
            "book_method",
            "book_method",
            _("Use declining balance or straight-line, not %(value)s.")
            % {"value": staging.get("book_method") or "—"},
        )
    rate: Decimal | None = None
    raw_rate = staging.get("rate")
    if raw_rate:
        rate = _decimal(raw_rate)
        if rate is None or not Decimal(0) < rate <= HUNDRED:
            row.fail("rate", "rate", _("Enter a rate above 0 % and up to 100 %."))
            rate = None
        else:
            rate = rate.quantize(CENT)
    life: int | None = None
    raw_life = staging.get("life_months")
    if raw_life:
        if raw_life.isdigit() and 0 < int(raw_life) <= MAX_USEFUL_LIFE_MONTHS:
            life = int(raw_life)
        else:
            row.fail("life_months", "life", _("Enter the useful life as 1 to 1,200 whole months."))
    if method == DepreciationMethod.DECLINING_BALANCE:
        if not raw_rate:
            row.fail("rate", "rate_required", _("Declining balance needs a rate, e.g. 20."))
        if raw_life:
            row.fail(
                "life_months",
                "life_not_used",
                _("Declining balance uses a rate, not a useful life: leave the life empty."),
            )
    elif method == DepreciationMethod.STRAIGHT_LINE:
        if not raw_life:
            row.fail(
                "life_months",
                "life_required",
                _("Straight-line needs a useful life in months, e.g. 60."),
            )
        if raw_rate:
            row.fail(
                "rate",
                "rate_not_used",
                _("Straight-line uses a useful life, not a rate: leave the rate empty."),
            )
    convention = Convention.FULL_MONTH
    if staging.get("convention"):
        found = CONVENTIONS.get(staging.get("convention").casefold())
        if found is None:
            row.fail("convention", "convention", _("Use full month or half month."))
        else:
            convention = found
    residual = Decimal("0.00")
    if staging.get("residual_pct"):
        value = _decimal(staging.get("residual_pct"))
        if value is None or not Decimal(0) <= value < HUNDRED:
            row.fail("residual_pct", "residual", _("Enter a residual from 0 % to less than 100 %."))
        else:
            residual = value.quantize(CENT)
    class_no = staging.get("cca_class_no").removeprefix("Class").strip()
    if not class_no:
        row.fail("cca_class_no", "cca_class_required", _("Enter the CCA class, e.g. 8."))
    elif class_no not in known:
        row.fail(
            "cca_class_no",
            "cca_class",
            _("There is no CCA class %(class_no)s in force in %(year)s.")
            % {"class_no": class_no, "year": report.tax_year},
        )
    half_year: bool | None = None
    raw_half = staging.get("half_year_rule").casefold()
    if raw_half in YES:
        half_year = True
    elif raw_half in NO:
        half_year = False
    elif raw_half:
        row.fail("half_year_rule", "half_year", _("Use yes or no."))
    if row.failed or method is None:
        return None
    return RowData(
        number=staging.number,
        category=category_key(category),
        label=label,
        book_method=method,
        rate=rate if method == DepreciationMethod.DECLINING_BALANCE else None,
        life_months=life if method == DepreciationMethod.STRAIGHT_LINE else None,
        convention=convention,
        residual_pct=residual,
        cca_class_no=class_no,
        half_year_rule=half_year,
    )


def _example(report: TemplateReport, parsed: ParsedTemplate) -> WorkedExample | None:
    rows = parsed.example_rows
    if not rows:
        return None
    first = _Row(report, parsed, rows[0], "example")
    category = category_key(rows[0].get("category"))
    if not category:
        first.fail("category", "example_category", _("Name the example's category."))
    elif category.casefold() not in {
        category_key(r.get("category")).casefold() for r in parsed.rows
    }:
        first.fail(
            "category",
            "example_category",
            _("%(category)s isn't a category of the template.") % {"category": category},
        )
    cost = _decimal(rows[0].get("cost"))
    if cost is None or cost <= 0:
        first.fail("cost", "example_cost", _("Enter the example's cost, above zero."))
    in_service = _date(rows[0].get("in_service_date"))
    if in_service is None:
        first.fail(
            "in_service_date", "example_date", _("Enter the in-service date like 2026-07-01.")
        )
    year_end = _month_day(rows[0].get("fiscal_year_end"))
    if year_end is None:
        first.fail(
            "fiscal_year_end", "example_year_end", _("Enter the fiscal year end like 12-31.")
        )
    years: list[YearFigure] = []
    failed = first.failed
    last_year: int | None = None
    for staging in rows:
        row = first if staging is rows[0] else _Row(report, parsed, staging, "example")
        raw_year = staging.get("year")
        charge = _decimal(staging.get("charge"))
        nbv = _decimal(staging.get("closing_nbv"))
        if not (raw_year.isdigit() and 1900 < int(raw_year) < 2200):
            row.fail("year", "example_year", _("Enter the fiscal year, e.g. 2026."))
        else:
            if last_year is not None and int(raw_year) != last_year + 1:
                row.fail("year", "example_years", _("List the fiscal years one after the other."))
            last_year = int(raw_year)
        if charge is None:
            row.fail("charge", "example_amount", _("Enter the year's amortization."))
        if nbv is None:
            row.fail("closing_nbv", "example_amount", _("Enter the net book value at year end."))
        if row.failed:
            failed = True
            continue
        assert charge is not None and nbv is not None  # noqa: S101 — checked just above
        years.append(YearFigure(int(raw_year), charge.quantize(CENT), nbv.quantize(CENT)))
    if failed or cost is None or in_service is None or year_end is None:
        return None
    return WorkedExample(category, cost.quantize(CENT), in_service, year_end, tuple(years))


def validate_template(parsed: ParsedTemplate, tax_year: int) -> TemplateReport:
    """Every row checked, every problem reported with its row and column (module docstring)."""
    report = TemplateReport(
        tax_year=tax_year, problems=list(parsed.problems), row_count=len(parsed.rows)
    )
    known = classes_in_force(tax_year)
    seen: dict[str, int] = {}
    for staging in parsed.rows:
        key = category_key(staging.get("category")).casefold()
        if key and key in seen:
            _Row(report, parsed, staging, "classes").fail(
                "category",
                "duplicate_category",
                _("%(category)s is already on row %(row)s: keep one row per category.")
                % {"category": staging.get("category"), "row": seen[key]},
            )
            _class_row(report, parsed, staging, known)  # its cells are still checked
            continue
        if key:
            seen[key] = staging.number
        found = _class_row(report, parsed, staging, known)
        if found is not None:
            report.rows.append(found)
    report.example = _example(report, parsed)
    return report
