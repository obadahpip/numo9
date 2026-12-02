"""Depreciation template files → staging rows (I-04-T03), on the B-03 parser and column mapping.

``parse_template(data, filename, …)`` reads the client's file with the shared spreadsheet parser
(``numo9.imports.parser.parse_file``: CSV encoding and delimiter detected, XLSX cell values as
text, header = first non-empty row, empty rows skipped, row numbers as in the file) and returns a
``ParsedTemplate``:

- the **classes** — the first visible worksheet that isn't the worked example (a CSV file's only
  sheet) — as ``StagingRow``s: the file's row number and ``{field: raw text}`` for the mapped
  columns, nothing converted yet (the validator, I-04-T04, does that and reports per cell);
- the **worked example** — a worksheet named ``Worked example`` (``Example``, ``Exemple``,
  ``Exemple de calcul``; case and accents ignored) of the same file, or the second CSV file
  (``example_data``) — as staging rows of its own table (``docs/specs/depreciation-templates.md``
  §4);
- the column mappings used — given (``columns`` / ``example_columns``, ``{header: field}``) or
  suggested from the headers in English and French (``imports.mapping.suggest`` over the entities
  ``assets.depreciation_template`` / ``assets.depreciation_template_example``);
- ``problems`` — what makes the file unusable as a whole: a mapping that misses a required field
  or maps two columns to one field (``imports.mapping.check_mapping``'s messages), no classes.

A file the parser can't read raises its ``ImportFileError`` (``ValidationError``) unchanged.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from numo9.imports.fields import ImportEntity, ImportField
from numo9.imports.mapping import as_columns, check_mapping, suggest
from numo9.imports.parser import ParsedFile, Sheet, parse_file

TEMPLATE_IMPORT = ImportEntity(
    "assets.depreciation_template",
    gettext_lazy("Depreciation template"),
    (
        ImportField(
            "category",
            gettext_lazy("Category"),
            ("asset category", "asset type", "class of asset", "category name"),
            ("type d'immobilisation", "catégorie d'actif", "type d'actif"),
            required=True,
            match_key=True,
        ),
        ImportField(
            "label",
            gettext_lazy("Description"),
            ("description", "notes", "details"),
            ("description", "remarques"),
        ),
        ImportField(
            "book_method",
            gettext_lazy("Book method"),
            ("method", "depreciation method", "amortization method", "book method"),
            ("méthode", "méthode d'amortissement"),
            required=True,
        ),
        ImportField(
            "rate",
            gettext_lazy("Rate (%)"),
            ("rate", "rate %", "rate (%)", "depreciation rate", "amortization rate"),
            ("taux", "taux (%)", "taux d'amortissement"),
        ),
        ImportField(
            "life_months",
            gettext_lazy("Useful life (months)"),
            ("life (months)", "useful life", "life", "months", "term (months)"),
            ("durée de vie (mois)", "durée de vie utile", "durée (mois)"),
        ),
        ImportField(
            "convention",
            gettext_lazy("Convention"),
            ("convention", "averaging", "first month"),
            ("convention",),
        ),
        ImportField(
            "residual_pct",
            gettext_lazy("Residual (%)"),
            ("residual %", "residual", "salvage %", "residual value %"),
            ("valeur résiduelle (%)", "valeur résiduelle"),
        ),
        ImportField(
            "cca_class_no",
            gettext_lazy("CCA class"),
            ("cca class", "cca", "class", "tax class", "cca class no"),
            ("catégorie dpa", "dpa", "catégorie de dpa"),
            required=True,
        ),
        ImportField(
            "half_year_rule",
            gettext_lazy("Half-year rule"),
            ("half-year rule", "half year", "half-year", "half year rule"),
            ("règle de la demi-année", "demi-année"),
        ),
    ),
)

EXAMPLE_IMPORT = ImportEntity(
    "assets.depreciation_template_example",
    gettext_lazy("Depreciation template worked example"),
    (
        ImportField(
            "category",
            gettext_lazy("Category"),
            ("asset category", "asset type"),
            ("type d'immobilisation", "catégorie d'actif"),
            required=True,
        ),
        ImportField(
            "cost", gettext_lazy("Cost"), ("capital cost", "amount"), ("coût",), required=True
        ),
        ImportField(
            "in_service_date",
            gettext_lazy("In-service date"),
            ("in service", "available for use", "date in service"),
            ("date de mise en service",),
            required=True,
        ),
        ImportField(
            "fiscal_year_end",
            gettext_lazy("Fiscal year end"),
            ("year end", "fye"),
            ("fin d'exercice",),
        ),
        ImportField(
            "year",
            gettext_lazy("Fiscal year"),
            ("year", "fiscal year"),
            ("exercice", "année"),
            required=True,
        ),
        ImportField(
            "charge",
            gettext_lazy("Amortization"),
            ("depreciation", "amortization", "charge", "expense"),
            ("amortissement",),
            required=True,
        ),
        ImportField(
            "closing_nbv",
            gettext_lazy("Closing NBV"),
            ("closing nbv", "nbv", "net book value", "closing net book value"),
            ("valeur comptable nette", "vcn"),
            required=True,
        ),
    ),
)

#: Worksheet names of the worked example (normalised: lower case, no accents).
EXAMPLE_SHEETS = frozenset({"worked example", "example", "exemple", "exemple de calcul"})


@dataclass(frozen=True)
class StagingRow:
    """One data row of a sheet: its row number in the file and the mapped cells as text."""

    number: int
    values: dict[str, str]

    def get(self, key: str) -> str:
        return self.values.get(key, "")


@dataclass(frozen=True)
class Problem:
    """A problem of the whole file (not of one cell): ``sheet`` classes / example."""

    sheet: str
    code: str
    message: str


@dataclass
class ParsedTemplate:
    filename: str
    format: str
    headers: tuple[str, ...]
    columns: dict[str, str]
    rows: list[StagingRow]
    example_headers: tuple[str, ...] = ()
    example_columns: dict[str, str] = field(default_factory=dict)
    example_rows: list[StagingRow] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)

    @property
    def has_example(self) -> bool:
        return bool(self.example_rows)

    def header_of(self, key: str, *, example: bool = False) -> str:
        """The file's header mapped to field ``key`` (the column named in errors)."""
        columns = self.example_columns if example else self.columns
        for header, target in columns.items():
            if target == key:
                return header
        entity = EXAMPLE_IMPORT if example else TEMPLATE_IMPORT
        try:
            return str(entity.field(key).label)
        except KeyError:
            return key


def _normalised(name: str) -> str:
    text = unicodedata.normalize("NFKD", name.strip().casefold())
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


def split_sheets(parsed: ParsedFile) -> tuple[Sheet, Sheet | None]:
    """(classes sheet, worked-example sheet or None) of a parsed file."""
    example = next((s for s in parsed.sheets if _normalised(s.name) in EXAMPLE_SHEETS), None)
    classes = next((s for s in parsed.sheets if s is not example), None)
    if classes is None:  # a workbook holding only the example sheet
        classes = parsed.sheets[0]
    return classes, example


def staging_rows(sheet: Sheet, columns: Mapping[str, str]) -> list[StagingRow]:
    """The sheet's rows as ``{field: text}`` for the mapped columns; rows blank in every mapped
    column are skipped."""
    index = {header: position for position, header in enumerate(sheet.headers)}
    mapped = [(index[h], f) for h, f in columns.items() if f and h in index]
    rows: list[StagingRow] = []
    for row in sheet.rows:
        values = {f: (row.cells[p] if p < len(row.cells) else "").strip() for p, f in mapped}
        if any(values.values()):
            rows.append(StagingRow(row.number, values))
    return rows


def _mapping(
    entity: ImportEntity, sheet: Sheet, given: Mapping[str, str] | None, label: str
) -> tuple[dict[str, str], list[Problem]]:
    columns = dict(given) if given else as_columns(suggest(entity.key, sheet.headers))
    columns = {h: f for h, f in columns.items() if h in sheet.headers}
    problems: list[Problem] = []
    try:
        check_mapping(entity.key, columns)
    except ValidationError as error:
        for item in error.error_dict.get("columns", []):
            for message in item.messages:
                problems.append(Problem(label, item.code or "imports.mapping.invalid", message))
    return columns, problems


def parse_template(
    data: bytes,
    filename: str,
    *,
    columns: Mapping[str, str] | None = None,
    example_data: bytes | None = None,
    example_filename: str = "",
    example_columns: Mapping[str, str] | None = None,
) -> ParsedTemplate:
    """Read a template file (and its separate worked-example file) into staging rows (module
    docstring)."""
    parsed = parse_file(data, filename or "template.csv")
    classes, example_sheet = split_sheets(parsed)
    if example_data is not None:
        example_sheet = parse_file(example_data, example_filename or "example.csv").sheet
    mapped, problems = _mapping(TEMPLATE_IMPORT, classes, columns, "classes")
    result = ParsedTemplate(
        filename=parsed.filename,
        format=parsed.format,
        headers=classes.headers,
        columns=mapped,
        rows=staging_rows(classes, mapped),
        problems=problems,
    )
    if not result.rows and not problems:  # (unmapped columns are the problem, not the rows)
        result.problems.append(
            Problem("classes", "assets.templates.no_rows", _("The file has no classes."))
        )
    if example_sheet is not None:
        example_mapped, example_problems = _mapping(
            EXAMPLE_IMPORT, example_sheet, example_columns, "example"
        )
        result.example_headers = example_sheet.headers
        result.example_columns = example_mapped
        result.example_rows = staging_rows(example_sheet, example_mapped)
        result.problems.extend(example_problems)
    return result


def register() -> None:
    """Register the two entities with the B-03 framework (header suggestions, mapping checks)."""
    from numo9.imports.fields import register_entity

    register_entity(TEMPLATE_IMPORT)
    register_entity(EXAMPLE_IMPORT)


__all__: list[Any] = [
    "EXAMPLE_IMPORT",
    "TEMPLATE_IMPORT",
    "ParsedTemplate",
    "Problem",
    "StagingRow",
    "parse_template",
    "register",
    "split_sheets",
    "staging_rows",
]
