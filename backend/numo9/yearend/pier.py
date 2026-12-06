"""PIER-style review of the T4 pay (N-08-T07): expected vs deducted CPP / CPP2 (QPP / QPP2 in
Québec) and EI per employee and province of employment, and the shortfall report.

The CRA's Pensionable and Insurable Earnings Review (PIER) recomputes, after the T4s are filed,
what each employee should have contributed on the year's earnings and assesses the employer for
any shortfall — **both** the employee's and the employer's share. ``review(organisation,
tax_year)`` does the same before filing, from the T4 aggregator's drafts (``t4.collect``: the
posted pay of the year, uncapped bases, the deductions taken) and the **edition** in force on
31 December for the province (``t4.year_constants`` — no figure is coded here):

- **months** — *PM*, the months of the year inside the CPP / QPP age window (and before an
  election or disability, ``statutory.inputs.pension_status`` with the worker's statutory record);
- **pension** — ``min(rate × max(0, pensionable − basic exemption × PM ÷ 12),
  maximum × PM ÷ 12)``; nothing when the worker is CPP/QPP-exempt (box 28);
- **second pension** — ``min(second rate × max(0, min(pensionable, YAMPE) − YMPE),
  second maximum × PM ÷ 12)``;
- **EI** — ``min(rate × min(insurable, MIE), maximum premium)`` at the province's rate (Québec:
  reduced); nothing when EI-exempt;
- each to the cent (half-up). ``difference = expected − deducted``: more than ``TOLERANCE`` is a
  **shortfall** (the employer owes it and the same again as its share — EI: × the edition's
  employer multiplier), less than −``TOLERANCE`` an **over-deduction** (the employee recovers it
  on the income tax return; the usual cause is the pro-rated basic exemption of a part-year
  employee), else **ok**. A reduced EI employer rate (``inputs.ei_multiplier_for``) replaces the
  edition's multiplier.

Without an edition for the province the row is ``not_checked``. ``PierReport.as_dict()`` is what
the year-end API answers (``GET …/<year>/t4/review``) and the hub's readiness card counts.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from . import boxes as box_catalogue
from .t4 import T4Draft, collect, year_constants
from .t4_checks import TOLERANCE

ZERO = Decimal("0.00")
MONTHS = Decimal("12")
OK, SHORTFALL, OVER, NOT_CHECKED = "ok", "shortfall", "over", "not_checked"


@dataclass(frozen=True)
class Line:
    """One contribution of one employee: what should have been deducted and what was."""

    key: str  # "pension" | "pension2" | "ei"
    plan: str  # "CPP" / "CPP2" / "QPP" / "QPP2" / "EI"
    box: str
    earnings: Decimal
    expected: Decimal
    deducted: Decimal
    employer_multiplier: Decimal = Decimal("1")

    @property
    def difference(self) -> Decimal:
        return box_catalogue.money(self.expected - self.deducted)

    @property
    def status(self) -> str:
        if self.difference > TOLERANCE:
            return SHORTFALL
        if self.difference < -TOLERANCE:
            return OVER
        return OK

    @property
    def employer_shortfall(self) -> Decimal:
        if self.status != SHORTFALL:
            return ZERO
        return box_catalogue.money(self.difference * self.employer_multiplier)

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "plan": self.plan,
            "box": self.box,
            "earnings": box_catalogue.as_text(self.earnings),
            "expected": box_catalogue.as_text(self.expected),
            "deducted": box_catalogue.as_text(self.deducted),
            "difference": box_catalogue.as_text(self.difference),
            "status": self.status,
            "employer_shortfall": box_catalogue.as_text(self.employer_shortfall),
        }


@dataclass
class Row:
    worker: Any
    province: str
    months: int | None
    lines: list[Line] = field(default_factory=list)

    @property
    def status(self) -> str:
        if self.months is None:
            return NOT_CHECKED
        statuses = {line.status for line in self.lines}
        for status in (SHORTFALL, OVER):
            if status in statuses:
                return status
        return OK

    @property
    def shortfall(self) -> Decimal:
        """Employee shortfall (what should have been deducted and wasn't)."""
        return sum((line.difference for line in self.lines if line.status == SHORTFALL), ZERO)

    @property
    def employer_shortfall(self) -> Decimal:
        return sum((line.employer_shortfall for line in self.lines), ZERO)

    def line(self, key: str) -> Line | None:
        return next((line for line in self.lines if line.key == key), None)

    def as_dict(self) -> dict[str, Any]:
        worker = self.worker
        return {
            "worker": {
                "id": str(worker.public_id),
                "name": worker.legal_name,
                "employee_number": worker.employee_number,
            },
            "province": self.province,
            "months": self.months,
            "status": self.status,
            "lines": [line.as_dict() for line in self.lines],
            "shortfall": box_catalogue.as_text(self.shortfall),
            "employer_shortfall": box_catalogue.as_text(self.employer_shortfall),
        }


@dataclass
class PierReport:
    tax_year: int
    rows: list[Row]

    @property
    def shortfalls(self) -> list[Row]:
        return [row for row in self.rows if row.status == SHORTFALL]

    @property
    def total_shortfall(self) -> Decimal:
        return sum((row.shortfall for row in self.rows), ZERO)

    @property
    def total_employer_shortfall(self) -> Decimal:
        return sum((row.employer_shortfall for row in self.rows), ZERO)

    def as_dict(self) -> dict[str, Any]:
        return {
            "tax_year": self.tax_year,
            "rows": [row.as_dict() for row in self.rows],
            "shortfall_count": len(self.shortfalls),
            "over_count": sum(1 for row in self.rows if row.status == OVER),
            "not_checked": sum(1 for row in self.rows if row.status == NOT_CHECKED),
            "total_shortfall": box_catalogue.as_text(self.total_shortfall),
            "total_employer_shortfall": box_catalogue.as_text(self.total_employer_shortfall),
            "total_owed": box_catalogue.as_text(
                self.total_shortfall + self.total_employer_shortfall
            ),
        }


def _months(draft: T4Draft, constants: Any, tax_year: int) -> int:
    from numo9.payroll.statutory.inputs import pension_status, record_for

    end = dt.date(tax_year, 12, 31)
    _reason, months = pension_status(
        getattr(draft.worker, "date_of_birth", None), record_for(draft.worker, end), constants, end
    )
    return int(months)


def review_draft(
    draft: T4Draft, constants: Any, tax_year: int, ei_multiplier: Decimal | None = None
) -> Row:
    """The PIER row of one T4 draft (module docstring)."""
    if constants is None:
        return Row(worker=draft.worker, province=draft.province, months=None)
    months = _months(draft, constants, tax_year)
    share = Decimal(months) / MONTHS
    pension = constants.pension
    first, second = ("17", "17A") if draft.quebec else ("16", "16A")
    pensionable = draft.bases.get("pensionable", ZERO)
    insurable = draft.bases.get("insurable", ZERO)
    pension_exempt = bool(draft.details.get("exempt_cpp_qpp"))
    if pension_exempt:
        expected1 = expected2 = ZERO
    else:
        exemption = Decimal(pension.basic_exemption) * share
        expected1 = min(
            Decimal(pension.rate) * max(ZERO, pensionable - exemption),
            Decimal(pension.max_contribution) * share,
        )
        expected2 = min(
            Decimal(pension.second_rate)
            * max(ZERO, min(pensionable, Decimal(pension.yampe)) - Decimal(pension.ympe)),
            Decimal(pension.second_max_contribution) * share,
        )
    ei = constants.ei
    expected_ei = (
        ZERO
        if draft.details.get("exempt_ei")
        else min(Decimal(ei.rate) * min(insurable, Decimal(ei.mie)), Decimal(ei.max_premium))
    )
    plan = str(pension.plan)
    lines = [
        Line(
            "pension",
            plan,
            first,
            pensionable,
            box_catalogue.money(expected1),
            box_catalogue.money(draft.raw.get(first, ZERO)),
        ),
        Line(
            "pension2",
            f"{plan}2",
            second,
            pensionable,
            box_catalogue.money(expected2),
            box_catalogue.money(draft.raw.get(second, ZERO)),
        ),
        Line(
            "ei",
            "EI",
            "18",
            insurable,
            box_catalogue.money(expected_ei),
            box_catalogue.money(draft.raw.get("18", ZERO)),
            employer_multiplier=(
                ei_multiplier if ei_multiplier is not None else Decimal(ei.employer_multiplier)
            ),
        ),
    ]
    return Row(worker=draft.worker, province=draft.province, months=months, lines=lines)


def review(organisation: Any, tax_year: int) -> PierReport:
    """The PIER-style review of the year's T4 pay (module docstring)."""
    from numo9.payroll.statutory.inputs import ei_multiplier_for

    editions: dict[str, Any] = {}
    rows: list[Row] = []
    # a reduced EI employer rate (seam of N-04) applies to the employer's share of a shortfall
    multiplier = ei_multiplier_for(organisation, dt.date(tax_year, 12, 31))
    for draft in collect(organisation, tax_year):
        if draft.province not in editions:
            editions[draft.province] = year_constants(tax_year, draft.province)
        rows.append(review_draft(draft, editions[draft.province], tax_year, multiplier))
    return PierReport(tax_year=tax_year, rows=rows)
