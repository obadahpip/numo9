"""Lender statements (FN-03-T11, EXTRA X8): import the lender's figures and list where they differ
from the schedule.

**Reading** — ``read_rows(data, file_name)``: a CSV or XLSX file with a header row; the columns
are found by name, case and accents aside: *date* (date, payment date, transaction date, due
date), *payment* (payment, amount, payment amount, total), *interest*, *principal*, *balance*
(balance, closing balance, outstanding, principal balance, balance owing). Dates as 2027-02-01,
1 Feb 2027, Feb 1, 2027 (day first when ambiguous: 01/02/2027 = 1 Feb); amounts as 1,234.56,
$1,234.56, (12.00) or −12.00. A statement on paper or in a PDF is typed in instead
(``manual_rows``: the same five figures per row). A row without a date or a figure, an unreadable
date or amount and a file without a date column are refused (``LenderStatementInvalid``,
``finance.lender_statement.*``, naming the row).

**Recording** — ``record_statement(loan, rows, source=…, file_name=…)`` stores a
``LenderStatement`` with its ``LenderStatementLine``s (statement date = the last row's date).

**Matching** — ``match_statement(statement)`` pairs each statement row with the active schedule's
payment of the same date (the payment date or the contractual due date, else the nearest within
``DATE_WINDOW`` days) and compares payment, interest, principal and balance (the closing balance
after the payment) where the lender shows them: a figure differing by more than ``TOLERANCE``
(0.01) is a **difference**, with the §3.5 message — "The lender's statement shows a balance of
$33,526.68, but the schedule shows $33,524.43 after the 1 Feb 2027 payment. Review the payment or
record a rate change." Statement rows with no schedule payment, and schedule payments inside the
statement's period that the statement doesn't show, are listed apart (never flagged as wrong).
Nothing posts: the accountant reviews the payment or records a rate change (FN-02).
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import (
    LenderStatement,
    LenderStatementLine,
    Loan,
    LoanScheduleLine,
    StatementSource,
)

TOLERANCE = Decimal("0.01")
DATE_WINDOW = 3
FIGURES = ("payment", "interest", "principal", "balance")
HEADERS: dict[str, tuple[str, ...]] = {
    "date": (
        "date",
        "payment date",
        "transaction date",
        "due date",
        "posting date",
        "effective date",
    ),
    "payment": ("payment", "amount", "payment amount", "total", "total payment"),
    "interest": ("interest", "interest paid", "interest amount"),
    "principal": ("principal", "principal paid", "principal amount"),
    "balance": (
        "balance",
        "closing balance",
        "outstanding",
        "principal balance",
        "balance owing",
        "remaining balance",
        "loan balance",
    ),
}
MAX_ROWS = 2000


class LenderStatementInvalid(ValidationError):
    """The statement can't be read (code ``finance.lender_statement.…``)."""


def _invalid(message: str, code: str, **params: Any) -> LenderStatementInvalid:
    return LenderStatementInvalid(message % params if params else message, code=code)


@dataclass(frozen=True)
class StatementRow:
    row: int
    date: dt.date
    payment: Decimal | None = None
    interest: Decimal | None = None
    principal: Decimal | None = None
    balance: Decimal | None = None


def _fold(text: Any) -> str:
    plain = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain.lower()).split())


def parse_amount(value: Any, row: int, column: str) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, int | float | Decimal) and not isinstance(value, bool):
        return Decimal(str(value)).quantize(Decimal("0.01"))
    text = str(value).strip().replace("−", "-")
    if not text:
        return None
    negative = text.startswith("(") and text.endswith(")")
    cleaned = re.sub(r"[\s$,()]|CAD", "", text)
    try:
        amount = Decimal(cleaned).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise _invalid(
            _("Row %(row)s: “%(value)s” in %(column)s isn't an amount. Enter it like 1,234.56."),
            "finance.lender_statement.amount",
            row=row,
            value=text,
            column=column,
        ) from None
    return -amount if negative else amount


def parse_date(value: Any, row: int) -> dt.date:
    from dateutil import parser as dateparser

    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    text = str(value or "").strip()
    if not text:
        raise _invalid(
            _("Row %(row)s has no date. Every row needs the payment date."),
            "finance.lender_statement.date_missing",
            row=row,
        )
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            return dt.date.fromisoformat(text)
        return dateparser.parse(text, dayfirst=True).date()
    except (ValueError, OverflowError):
        raise _invalid(
            _("Row %(row)s: “%(value)s” isn't a date. Enter it like 2027-02-01 or 1 Feb 2027."),
            "finance.lender_statement.date",
            row=row,
            value=text,
        ) from None


def _columns(header: Iterable[Any]) -> dict[str, int]:
    found: dict[str, int] = {}
    for index, name in enumerate(header):
        folded = _fold(name)
        for key, aliases in HEADERS.items():
            if key not in found and folded in aliases:
                found[key] = index
    if "date" not in found:
        raise _invalid(
            _(
                "The file has no date column. Name the columns Date, Payment, Interest, "
                "Principal and Balance (any of them but the date may be missing)."
            ),
            "finance.lender_statement.no_date_column",
        )
    if not set(found) & set(FIGURES):
        raise _invalid(
            _("The file has no payment, interest, principal or balance column."),
            "finance.lender_statement.no_figures",
        )
    return found


def _table(data: bytes, file_name: str) -> list[list[Any]]:
    name = file_name.lower()
    if name.endswith(".xlsx"):
        from openpyxl import load_workbook

        try:
            book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception:  # noqa: BLE001 — any unreadable workbook is the same refusal
            raise _invalid(
                _("%(name)s can't be read as an Excel workbook."),
                "finance.lender_statement.unreadable",
                name=file_name,
            ) from None
        sheet = book.worksheets[0]
        return [list(row) for row in sheet.iter_rows(values_only=True)]
    if name.endswith(".csv") or name.endswith(".txt"):
        text = data.decode("utf-8-sig", errors="replace")
        return [list(row) for row in csv.reader(io.StringIO(text))]
    raise _invalid(
        _("%(name)s isn't a CSV or Excel file. For a PDF statement, type its rows in instead."),
        "finance.lender_statement.file_type",
        name=file_name,
    )


def read_rows(data: bytes, file_name: str) -> list[StatementRow]:
    """The statement rows of a CSV / XLSX file (module docstring)."""
    table = [row for row in _table(data, file_name) if any(str(v or "").strip() for v in row)]
    if not table:
        raise _invalid(_("The file is empty."), "finance.lender_statement.empty")
    columns = _columns(table[0])
    rows = []
    for number, values in enumerate(table[1 : MAX_ROWS + 1], start=2):

        def cell(key: str, values: list[Any] = values) -> Any:
            index = columns.get(key)
            return values[index] if index is not None and index < len(values) else None

        figures = {key: parse_amount(cell(key), number, key) for key in FIGURES}
        if all(value is None for value in figures.values()):
            continue  # a note or a subtotal line without figures
        rows.append(StatementRow(number, parse_date(cell("date"), number), **figures))
    if not rows:
        raise _invalid(_("The file has no rows with figures."), "finance.lender_statement.empty")
    return rows


def manual_rows(items: Iterable[Mapping[str, Any]]) -> list[StatementRow]:
    """Rows typed in from a PDF or paper statement (``{date, payment, interest, principal,
    balance}`` each)."""
    rows = []
    for number, item in enumerate(items, start=1):
        figures = {key: parse_amount(item.get(key), number, key) for key in FIGURES}
        if all(value is None for value in figures.values()):
            raise _invalid(
                _("Row %(row)s has no figures. Enter at least the balance or the payment."),
                "finance.lender_statement.row_empty",
                row=number,
            )
        rows.append(StatementRow(number, parse_date(item.get("date"), number), **figures))
    if not rows:
        raise _invalid(_("Enter at least one row."), "finance.lender_statement.empty")
    return rows


def record_statement(
    loan: Loan,
    rows: list[StatementRow],
    *,
    source: str = StatementSource.MANUAL,
    file_name: str = "",
    user: Any = None,
) -> LenderStatement:
    by = user if getattr(user, "is_authenticated", False) else None
    with org_context(loan.organisation), transaction.atomic():
        statement = LenderStatement(
            organisation=loan.organisation,
            loan=loan,
            source=source,
            file_name=file_name[:255],
            statement_date=max(row.date for row in rows),
            created_by=by,
        )
        statement.save()
        LenderStatementLine.objects.bulk_create(
            LenderStatementLine(
                organisation=loan.organisation,
                statement=statement,
                row=row.row,
                date=row.date,
                payment=row.payment,
                interest=row.interest,
                principal=row.principal,
                balance=row.balance,
            )
            for row in rows
        )
    return statement


# ---- matching -----------------------------------------------------------------------------


@dataclass(frozen=True)
class FigureDifference:
    figure: str
    lender: Decimal
    schedule: Decimal

    @property
    def difference(self) -> Decimal:
        return self.lender - self.schedule


@dataclass(frozen=True)
class MatchedRow:
    row: StatementRow
    line: LoanScheduleLine | None
    differences: tuple[FigureDifference, ...] = ()

    @property
    def message(self) -> str:
        return difference_message(self) if self.differences else ""

    def as_dict(self) -> dict[str, Any]:
        def money(value: Decimal | None) -> str | None:
            return None if value is None else f"{value:.2f}"

        line = self.line
        return {
            "row": self.row.row,
            "date": self.row.date.isoformat(),
            "lender": {key: money(getattr(self.row, key)) for key in FIGURES},
            "schedule": (
                {
                    "n": line.n,
                    "date": line.date.isoformat(),
                    "payment": money(line.payment),
                    "interest": money(line.interest),
                    "principal": money(line.principal),
                    "balance": money(line.closing),
                }
                if line is not None
                else None
            ),
            "differences": [
                {
                    "figure": d.figure,
                    "lender": money(d.lender),
                    "schedule": money(d.schedule),
                    "difference": money(d.difference),
                }
                for d in self.differences
            ],
            "message": self.message,
        }


@dataclass(frozen=True)
class StatementMatch:
    rows: tuple[MatchedRow, ...]
    missing: tuple[LoanScheduleLine, ...] = field(default=())

    @property
    def differences(self) -> list[MatchedRow]:
        return [row for row in self.rows if row.differences]

    @property
    def unmatched(self) -> list[MatchedRow]:
        return [row for row in self.rows if row.line is None]

    @property
    def summary(self) -> str:
        first = self.differences[0] if self.differences else None
        if first is None:
            return _("The lender's statement agrees with the schedule.")
        return first.message

    def as_dict(self) -> dict[str, Any]:
        return {
            "rows": [row.as_dict() for row in self.rows],
            "differences": len(self.differences),
            "not_in_schedule": [row.row.row for row in self.unmatched],
            "not_on_statement": [
                {"n": line.n, "date": line.date.isoformat(), "payment": f"{line.payment:.2f}"}
                for line in self.missing
            ],
            "summary": self.summary,
        }


SCHEDULE_FIGURE = {
    "payment": "payment",
    "interest": "interest",
    "principal": "principal",
    "balance": "closing",
}


def _dollars(value: Decimal) -> str:
    from numo9.ledger.cash_guard import format_signed

    text = format_signed(value)
    return f"−${text[1:]}" if text.startswith("−") else f"${text}"


def difference_message(row: MatchedRow) -> str:
    """The §3.5 message of a row's first difference (balance first: it is what the lender
    claims is owed)."""
    from numo9.ledger.cash_guard import format_day

    order = sorted(
        row.differences,
        key=lambda d: ("balance", "interest", "principal", "payment").index(d.figure),
    )
    first = order[0]
    day = format_day(row.line.date if row.line is not None else row.row.date)
    params = {"lender": _dollars(first.lender), "schedule": _dollars(first.schedule), "date": day}
    if first.figure == "balance":
        text = _(
            "The lender's statement shows a balance of %(lender)s, but the schedule shows "
            "%(schedule)s after the %(date)s payment. Review the payment or record a rate change."
        )
    elif first.figure == "interest":
        text = _(
            "The lender's statement shows interest of %(lender)s on the %(date)s payment, but the "
            "schedule shows %(schedule)s. Review the payment or record a rate change."
        )
    elif first.figure == "principal":
        text = _(
            "The lender's statement shows principal of %(lender)s on the %(date)s payment, but "
            "the schedule shows %(schedule)s. Review the payment or record a rate change."
        )
    else:
        text = _(
            "The lender's statement shows a payment of %(lender)s on %(date)s, but the schedule "
            "shows %(schedule)s. Review the payment or record a rate change."
        )
    return text % params


def _pair(
    row: StatementRow, lines: list[LoanScheduleLine], taken: set[int]
) -> LoanScheduleLine | None:
    exact = [ln for ln in lines if ln.n not in taken and row.date in (ln.date, ln.due)]
    if exact:
        return exact[0]
    near = sorted(
        (abs((ln.date - row.date).days), ln.n, ln)
        for ln in lines
        if ln.n not in taken and abs((ln.date - row.date).days) <= DATE_WINDOW
    )
    return near[0][2] if near else None


def compare(rows: Iterable[StatementRow], lines: list[LoanScheduleLine]) -> StatementMatch:
    """Pair and compare (module docstring)."""
    ordered = sorted(rows, key=lambda r: (r.date, r.row))
    taken: set[int] = set()
    matched = []
    for row in ordered:
        line = _pair(row, lines, taken)
        differences: list[FigureDifference] = []
        if line is not None:
            taken.add(line.n)
            for figure in FIGURES:
                lender = getattr(row, figure)
                ours = getattr(line, SCHEDULE_FIGURE[figure])
                if lender is not None and abs(lender - ours) > TOLERANCE:
                    differences.append(FigureDifference(figure, lender, ours))
        matched.append(MatchedRow(row, line, tuple(differences)))
    missing: tuple[LoanScheduleLine, ...] = ()
    if ordered:
        start, end = ordered[0].date, ordered[-1].date
        missing = tuple(
            ln for ln in lines if ln.n not in taken and start <= ln.date <= end and ln.payment > 0
        )
    return StatementMatch(tuple(matched), missing)


def match_statement(statement: LenderStatement) -> StatementMatch:
    """Compare a stored statement with the loan's active schedule (module docstring)."""
    with org_context(statement.organisation):
        rows = [
            StatementRow(
                line.row, line.date, line.payment, line.interest, line.principal, line.balance
            )
            for line in statement.lines.order_by("date", "row")
        ]
        lines = list(
            LoanScheduleLine.objects.filter(
                organisation=statement.organisation,
                version__loan_id=statement.loan_id,
                version__active=True,
            ).order_by("n")
        )
    return compare(rows, lines)


__all__ = [
    "LenderStatementInvalid",
    "StatementMatch",
    "StatementRow",
    "compare",
    "manual_rows",
    "match_statement",
    "read_rows",
    "record_statement",
]
