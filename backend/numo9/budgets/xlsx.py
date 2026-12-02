"""Budget XLSX export and import (K-04-T05): the grid as a spreadsheet and back.

**Export** — ``export_budget(budget)`` → ``(content, content type, file name)``: one worksheet
"Budget" with the header ``Account code · Account name · Project · <one column per month,
YYYY-MM> · Total`` and one row per grid row (``services.read_grid``); amounts as numbers with two
decimals; the Total column is a ``SUM`` formula of the months (Excel shows it; the import ignores
it). A second worksheet "About" names the budget, fiscal year, version, book and status.

**Import** — ``import_budget(budget, data, filename, dry_run=True)`` reads a CSV or XLSX (the
shared parser, ``numo9.imports.parser``: encodings, ``;`` delimiters, formulas as their values)
whose header has **Account code** (or ``Account``, ``Code``, ``Compte``), optionally **Project**
(``Projet``), and month columns named ``YYYY-MM`` (``2026-01``) or ``Jan 2026``; months the budget
doesn't have are refused, missing months are zero; ``Account name`` and ``Total`` are ignored.
Every row goes through the grid checks (``services.check_rows``) — every problem is reported
with its file row number and nothing is written. A real run **replaces** the grid with the file
(``save_grid``). So export → import gives back the same grid (round trip).
"""

from __future__ import annotations

import datetime as dt
import io
import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.imports.parser import Sheet, parse_file

from .models import Budget, BudgetBook, BudgetError, BudgetStatus, BudgetVersion
from .services import GridError, check_rows, read_grid, save_grid

XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ACCOUNT_HEADERS = ("account code", "account", "code", "compte", "code du compte")
PROJECT_HEADERS = ("project", "projet", "project code", "code du projet")
MONTHS_EN = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFD", text or "")
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", text).strip().lower()


def month_of(header: str) -> dt.date | None:
    """``2026-01`` / ``2026-01-01`` / ``Jan 2026`` / ``January 2026`` → 1 Jan 2026."""
    text = _fold(header)
    found = re.fullmatch(r"(\d{4})-(\d{1,2})(?:-01)?(?:t00:00:00)?", text)
    if found:
        year, month = int(found[1]), int(found[2])
    else:
        found = re.fullmatch(r"([a-z]+)\.? (\d{4})", text)
        if not found or found[1][:3] not in MONTHS_EN:
            return None
        year, month = int(found[2]), MONTHS_EN.index(found[1][:3]) + 1
    if not 1 <= month <= 12:
        return None
    return dt.date(year, month, 1)


def export_budget(budget: Budget) -> tuple[bytes, str, str]:
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter

    grid = read_grid(budget)
    book = Workbook()
    sheet = book.active
    sheet.title = "Budget"
    months = [m.strftime("%Y-%m") for m in grid.months]
    sheet.append([_("Account code"), _("Account name"), _("Project"), *months, _("Total")])
    first, last = get_column_letter(4), get_column_letter(3 + len(months))
    for number, row in enumerate(grid.rows, start=2):
        sheet.append(
            [
                row.account.code,
                row.account.name,
                row.project.code if row.project is not None else "",
                *[float(a) for a in row.amounts],
                f"=SUM({first}{number}:{last}{number})",
            ]
        )
        for column in range(4, 5 + len(months)):
            sheet.cell(row=number, column=column).number_format = "#,##0.00"
    sheet.freeze_panes = "D2"
    about = book.create_sheet("About")
    for label, value in (
        (_("Budget"), budget.name),
        (_("Fiscal year"), f"FY{budget.fiscal_year}"),
        (_("Version"), str(BudgetVersion(budget.version).label)),
        (_("Book"), str(BudgetBook(budget.book).label)),
        (_("Status"), str(BudgetStatus(budget.status).label)),
    ):
        about.append([label, value])
    out = io.BytesIO()
    book.save(out)
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", budget.name).strip("-") or "budget"
    return out.getvalue(), XLSX_TYPE, f"{stem}-FY{budget.fiscal_year}.xlsx"


@dataclass
class Columns:
    account: str
    project: str | None
    months: dict[dt.date, str]


def _columns(budget: Budget, sheet: Sheet) -> Columns:
    folded = {_fold(h): h for h in sheet.headers}
    account = next((folded[h] for h in ACCOUNT_HEADERS if h in folded), None)
    if account is None:
        raise BudgetError.on(
            "file",
            _('The file needs an "Account code" column.'),
            "budgets.import.account_column",
        )
    project = next((folded[h] for h in PROJECT_HEADERS if h in folded), None)
    allowed = set(budget.months)
    months: dict[dt.date, str] = {}
    for header in sheet.headers:
        month = month_of(header)
        if month is None:
            continue
        if month not in allowed:
            raise BudgetError.on(
                "file",
                _("Column %(column)s isn't a month of FY%(year)s.")
                % {"column": header, "year": budget.fiscal_year},
                "budgets.import.month_column",
            )
        months[month] = header
    if not months:
        raise BudgetError.on(
            "file",
            _("The file has no month columns (2026-01, 2026-02…)."),
            "budgets.import.no_months",
        )
    return Columns(account, project, months)


@dataclass
class ImportResult:
    rows: int
    lines: int
    total: Decimal
    problems: list[dict[str, Any]]
    written: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "rows": self.rows,
            "lines": self.lines,
            "total": f"{self.total:.2f}",
            "problems": self.problems,
            "written": self.written,
        }


def import_budget(
    budget: Budget, data: bytes, filename: str, *, dry_run: bool = True, actor: Any = None
) -> ImportResult:
    sheet = parse_file(data, filename).sheet
    columns = _columns(budget, sheet)
    rows: list[dict[str, Any]] = []
    numbers: list[int] = []
    for record in sheet.rows:
        values = record.as_dict(sheet.headers)
        if not any(values.get(h, "") for h in [columns.account, *columns.months.values()]):
            continue
        rows.append(
            {
                "account": values.get(columns.account, ""),
                "project": values.get(columns.project, "") if columns.project else "",
                "amounts": [
                    values.get(columns.months[m], "") if m in columns.months else ""
                    for m in budget.months
                ],
            }
        )
        numbers.append(record.number)
    try:
        checked = check_rows(budget, rows)
    except GridError as error:
        problems = [
            {**p, "row": numbers[p["row"] - 1], "message": p["message"]} for p in error.problems
        ]
        return ImportResult(len(rows), 0, Decimal("0.00"), problems, False)
    lines = sum(1 for row in checked for a in row.amounts if a != 0)
    total = sum((row.total for row in checked), Decimal("0.00"))
    if dry_run:
        return ImportResult(len(rows), lines, total, [], False)
    save_grid(budget, rows, actor=actor)
    return ImportResult(len(rows), lines, total, [], True)
