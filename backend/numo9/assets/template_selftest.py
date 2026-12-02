"""Worked-example self-test of a depreciation template (I-04-T05).

``self_test(rows, example)`` amortizes the template's example asset with the row of its
category through the **I-02 book calculators** (``numo9.assets.book``) and compares, fiscal year
by fiscal year, the charge and the closing net book value with the figures the client supplied,
**to the cent**:

- the asset: the example's cost, in-service date, the row's method with its rate (declining
  balance) or useful life (straight-line), convention, and residual = cost × residual % (to the
  cent);
- the periods: the example's fiscal years (each ends on the example's year end in the year
  listed), passed both as the periods and as ``years`` — declining balance on each fiscal year's
  opening value, exactly as the depreciation runs post it (I-02-T03);
- the result: ``SelfTestResult`` — ``passed`` (every year equal), ``failed`` (the diff: year,
  expected, computed and the difference of the charge and the NBV), ``missing`` (no worked
  example) or ``no_row`` (the example's category has no valid row).

Only ``passed`` lets a version be published (``require_reproduced`` raises ``SelfTestFailed``
with the result otherwise; I-04-T06). The result is stored on the version (``self_test``) as
``as_json()``.
"""

from __future__ import annotations

import calendar
import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from . import book
from .template_validation import WorkedExample, category_key

Status = Literal["passed", "failed", "missing", "no_row"]
HUNDRED = Decimal("100")


@dataclass(frozen=True)
class SelfTestLine:
    year: int
    period_start: dt.date
    period_end: dt.date
    expected_charge: Decimal
    computed_charge: Decimal
    expected_nbv: Decimal
    computed_nbv: Decimal

    @property
    def ok(self) -> bool:
        return (
            self.expected_charge == self.computed_charge and self.expected_nbv == self.computed_nbv
        )

    def as_json(self) -> dict[str, Any]:
        return {
            "year": self.year,
            "period_start": self.period_start.isoformat(),
            "period_end": self.period_end.isoformat(),
            "expected_charge": f"{self.expected_charge:.2f}",
            "computed_charge": f"{self.computed_charge:.2f}",
            "charge_difference": f"{self.computed_charge - self.expected_charge:.2f}",
            "expected_nbv": f"{self.expected_nbv:.2f}",
            "computed_nbv": f"{self.computed_nbv:.2f}",
            "nbv_difference": f"{self.computed_nbv - self.expected_nbv:.2f}",
            "ok": self.ok,
        }


@dataclass(frozen=True)
class SelfTestResult:
    status: Status
    category: str = ""
    method: str = ""
    lines: tuple[SelfTestLine, ...] = field(default_factory=tuple)

    @property
    def ok(self) -> bool:
        return self.status == "passed"

    @property
    def message(self) -> str:
        if self.status == "passed":
            return _("Worked example reproduced to the cent.")
        if self.status == "missing":
            return _(
                "The template has no worked example: add a Worked example sheet (or file) so it "
                "can be checked before publishing."
            )
        if self.status == "no_row":
            return _("The worked example's category %(category)s has no valid row.") % {
                "category": self.category
            }
        wrong = [line.year for line in self.lines if not line.ok]
        return _(
            "The worked example doesn't match the computed schedule in %(years)s: correct the "
            "template or the example."
        ) % {"years": ", ".join(str(year) for year in wrong)}

    def as_json(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "ok": self.ok,
            "message": self.message,
            "category": self.category,
            "method": self.method,
            "lines": [line.as_json() for line in self.lines],
        }


class SelfTestFailed(ValidationError):
    """Publishing refused: the worked example isn't reproduced (``result`` holds the diff)."""

    def __init__(self, result: SelfTestResult) -> None:
        self.result = result
        super().__init__(result.message, code=f"assets.templates.self_test_{result.status}")


def _year_end(year: int, month: int, day: int) -> dt.date:
    return dt.date(year, month, min(day, calendar.monthrange(year, month)[1]))


def fiscal_periods(example: WorkedExample) -> list[book.Period]:
    """The example's fiscal years as periods (each ending on the year end of its year)."""
    month, day = example.fiscal_year_end
    periods = []
    for figure in example.years:
        end = _year_end(figure.year, month, day)
        start = _year_end(figure.year - 1, month, day) + dt.timedelta(days=1)
        periods.append(book.Period(start, end))
    return periods


def _settings(row: Any, example: WorkedExample) -> book.BookSettings:
    residual = book.cents(example.cost * Decimal(row.residual_pct or 0) / HUNDRED)
    return book.BookSettings(
        cost=example.cost,
        residual=residual,
        method=row.book_method,
        in_service_date=example.in_service_date,
        rate=Decimal(row.rate) if row.rate is not None else None,
        life_months=int(row.life_months) if row.life_months else None,
        convention=row.convention or "full_month",
    )


def self_test(rows: Iterable[Any], example: WorkedExample | None) -> SelfTestResult:
    """Recompute the worked example with the template's row (module docstring). ``rows`` are
    ``RowData`` (validation) or ``TemplateRow`` (a stored version)."""
    if example is None or not example.years:
        return SelfTestResult("missing")
    key = category_key(example.category).casefold()
    row = next((r for r in rows if r.category.casefold() == key), None)
    if row is None:
        return SelfTestResult("no_row", category=example.category)
    periods = fiscal_periods(example)
    charges = book.schedule(_settings(row, example), periods, years=periods)
    lines = tuple(
        SelfTestLine(
            year=figure.year,
            period_start=charge.period.start,
            period_end=charge.period.end,
            expected_charge=figure.charge,
            computed_charge=charge.charge,
            expected_nbv=figure.closing_nbv,
            computed_nbv=charge.closing_nbv,
        )
        for figure, charge in zip(example.years, charges, strict=True)
    )
    status: Status = "passed" if all(line.ok for line in lines) else "failed"
    return SelfTestResult(status, category=row.category, method=row.book_method, lines=lines)


def require_reproduced(rows: Iterable[Any], example: WorkedExample | None) -> SelfTestResult:
    """The self-test's result when it passed; ``SelfTestFailed`` (with the diff) otherwise."""
    result = self_test(rows, example)
    if not result.ok:
        raise SelfTestFailed(result)
    return result
