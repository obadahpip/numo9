"""T4 caps and consistency checks (N-08-T06).

``check_slip(slip)`` → the ``Violation`` list of one T4 slip; ``check_year(slip_year)`` → those of
every current T4 slip of the year that is not cancelled. Every figure comes from the **edition**
in force on 31 December of the tax year for the slip's province (``t4.year_constants`` →
``PayrollConstants``: CPP / QPP plan, EI, QPIP) — never from code. Without an edition the slip
gets one ``yearend.t4.no_edition`` warning and no figure check.

Checks (code — severity):

- **caps** — box 24 ≤ the MIE (``yearend.t4.box24_over_mie``), box 26 ≤ the YMPE
  (``yearend.t4.box26_over_ympe``), box 56 ≤ the QPIP maximum insurable earnings
  (``yearend.t4.box56_over_max``) — errors;
- **maxima** — box 16 ≤ the CPP maximum contribution, 16A ≤ the CPP2 maximum, 17 / 17A the same
  for the QPP, 18 ≤ the EI maximum premium of the province (Québec rate), 55 ≤ the QPIP maximum
  employee premium (``yearend.t4.over_maximum``) — errors (the CRA assesses the excess);
- **plan** — a Québec slip carries QPP (17 / 17A) and PPIP (55 / 56), never CPP (16 / 16A); a slip
  of another province the reverse (``yearend.t4.wrong_plan``) — error;
- **rates** — a contribution can't be more than the rate allows on the earnings reported:
  16 (17) ≤ the plan's rate × box 26, 18 ≤ the EI rate × box 24, 55 ≤ the QPIP rate × box 56, each
  plus ``TOLERANCE`` for rounding over the year's pays (``yearend.t4.over_rate``) — warning (the
  PIER review, N-08-T07, works out what should have been deducted);
- **earnings** — a contribution without the earnings it was taken on: 16 / 17 without box 26,
  18 without box 24, 55 without box 56 (``yearend.t4.missing_earnings``) — warning;
- **second contributions** — 16A / 17A while box 26 is below the YMPE: the second contribution
  is only due on earnings above it (``yearend.t4.second_below_ympe``) — warning.

A ``Violation`` names the slip, the box, the amount, the limit and a message that says the cause
and the fix (phase plan §3.5). The year-end hub shows them as the slip's problem chips.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from . import boxes as box_catalogue
from .models import ReportType, Slip, SlipType, SlipYear

ZERO = Decimal("0.00")
#: Rounding allowance of the rate checks: a contribution is rounded at every pay.
TOLERANCE = Decimal("1.00")
QUEBEC = "QC"
ERROR, WARNING = "error", "warning"


@dataclass(frozen=True)
class Violation:
    code: str
    severity: str
    message: str
    box: str = ""
    amount: Decimal | None = None
    limit: Decimal | None = None
    slip: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "box": self.box,
            "amount": box_catalogue.as_text(self.amount) if self.amount is not None else None,
            "limit": box_catalogue.as_text(self.limit) if self.limit is not None else None,
            "slip": self.slip,
        }


def _money(value: Decimal) -> str:
    return f"{box_catalogue.money(value):,.2f}"


def _caps(constants: Any, quebec: bool) -> list[tuple[str, str, Decimal, str]]:
    """(box, code, limit, what) of the earnings caps."""
    found = [
        ("24", "yearend.t4.box24_over_mie", Decimal(constants.ei.mie), "MIE"),
        ("26", "yearend.t4.box26_over_ympe", Decimal(constants.pension.ympe), "YMPE"),
    ]
    if quebec and constants.qpip is not None:
        found.append(
            ("56", "yearend.t4.box56_over_max", Decimal(constants.qpip.max_insurable), "QPIP")
        )
    return found


def _maxima(constants: Any, quebec: bool) -> list[tuple[str, Decimal]]:
    pension = constants.pension
    first, second = ("17", "17A") if quebec else ("16", "16A")
    found = [
        (first, Decimal(pension.max_contribution)),
        (second, Decimal(pension.second_max_contribution)),
        ("18", Decimal(constants.ei.max_premium)),
    ]
    if quebec and constants.qpip is not None:
        found.append(("55", Decimal(constants.qpip.max_employee)))
    return found


def _rates(constants: Any, quebec: bool) -> list[tuple[str, str, Decimal]]:
    """(contribution box, earnings box, rate)."""
    found = [
        ("17" if quebec else "16", "26", Decimal(constants.pension.rate)),
        ("18", "24", Decimal(constants.ei.rate)),
    ]
    if quebec and constants.qpip is not None:
        found.append(("55", "56", Decimal(constants.qpip.employee_rate)))
    return found


def check_boxes(
    amounts: dict[str, Decimal], province: str, constants: Any, *, slip: str = ""
) -> list[Violation]:
    """The violations of a T4's box amounts in ``province`` against the edition (docstring)."""
    found: list[Violation] = []
    quebec = province == QUEBEC

    def box(code: str) -> Decimal:
        return amounts.get(code, ZERO)

    foreign = ("16", "16A") if quebec else ("17", "17A", "55", "56")
    for code in foreign:
        if box(code) > 0:
            found.append(
                Violation(
                    "yearend.t4.wrong_plan",
                    ERROR,
                    (
                        _(
                            "Box %(box)s is not used for employment in Québec: report QPP in "
                            "boxes 17 / 17A and PPIP in 55 / 56."
                        )
                        if quebec
                        else _(
                            "Box %(box)s is for employment in Québec, but this slip is for "
                            "%(province)s: report CPP in boxes 16 / 16A."
                        )
                    )
                    % {"box": code, "province": province},
                    box=code,
                    amount=box(code),
                    slip=slip,
                )
            )
    if constants is None:
        found.append(
            Violation(
                "yearend.t4.no_edition",
                WARNING,
                _(
                    "No payroll tables for %(province)s this year: the boxes can't be checked "
                    "against the maximums. Load the year's edition in Payroll settings."
                )
                % {"province": province},
                slip=slip,
            )
        )
        return found
    for code, rule, limit, what in _caps(constants, quebec):
        if box(code) > limit:
            found.append(
                Violation(
                    rule,
                    ERROR,
                    _(
                        "Box %(box)s (%(amount)s) is more than the %(year)s maximum %(what)s "
                        "(%(limit)s). Enter the earnings up to the maximum."
                    )
                    % {
                        "box": code,
                        "amount": _money(box(code)),
                        "year": constants.tax_year,
                        "what": what,
                        "limit": _money(limit),
                    },
                    box=code,
                    amount=box(code),
                    limit=limit,
                    slip=slip,
                )
            )
    for code, limit in _maxima(constants, quebec):
        if box(code) > limit:
            found.append(
                Violation(
                    "yearend.t4.over_maximum",
                    ERROR,
                    _(
                        "Box %(box)s (%(amount)s) is more than the %(year)s maximum of "
                        "%(limit)s. Refund the excess to the employee or correct the slip."
                    )
                    % {
                        "box": code,
                        "amount": _money(box(code)),
                        "year": constants.tax_year,
                        "limit": _money(limit),
                    },
                    box=code,
                    amount=box(code),
                    limit=limit,
                    slip=slip,
                )
            )
    for code, earnings, rate in _rates(constants, quebec):
        if box(code) <= 0:
            continue
        if earnings not in amounts:
            found.append(
                Violation(
                    "yearend.t4.missing_earnings",
                    WARNING,
                    _(
                        "Box %(box)s has contributions but box %(earnings)s (the earnings they "
                        "were taken on) is empty."
                    )
                    % {"box": code, "earnings": earnings},
                    box=earnings,
                    amount=box(code),
                    slip=slip,
                )
            )
            continue
        allowed = box_catalogue.money(rate * box(earnings))
        if box(code) > allowed + TOLERANCE:
            found.append(
                Violation(
                    "yearend.t4.over_rate",
                    WARNING,
                    _(
                        "Box %(box)s (%(amount)s) is more than %(rate)s %% of box %(earnings)s "
                        "(%(allowed)s). Review the deductions in the year's pay runs."
                    )
                    % {
                        "box": code,
                        "amount": _money(box(code)),
                        "rate": f"{(rate * 100).normalize():f}",
                        "earnings": earnings,
                        "allowed": _money(allowed),
                    },
                    box=code,
                    amount=box(code),
                    limit=allowed,
                    slip=slip,
                )
            )
    second = "17A" if quebec else "16A"
    ympe = Decimal(constants.pension.ympe)
    if box(second) > 0 and box("26") < ympe:
        found.append(
            Violation(
                "yearend.t4.second_below_ympe",
                WARNING,
                _(
                    "Box %(box)s has second contributions but box 26 (%(amount)s) is below the "
                    "YMPE (%(limit)s): they are only due on earnings above it."
                )
                % {"box": second, "amount": _money(box("26")), "limit": _money(ympe)},
                box=second,
                amount=box(second),
                limit=ympe,
                slip=slip,
            )
        )
    return found


def check_slip(slip: Slip, constants: Any = ...) -> list[Violation]:
    """The violations of one T4 slip (``constants``: the edition, looked up when not given)."""
    from .t4 import year_constants

    if slip.slip_type != SlipType.T4 or slip.report_type == ReportType.CANCELLED:
        return []
    if constants is ...:
        constants = year_constants(slip.slip_year.tax_year, slip.province)
    return check_boxes(slip.amounts(), slip.province, constants, slip=str(slip.public_id))


def check_year(slip_year: SlipYear) -> list[Violation]:
    """The violations of every current T4 slip of the year (``summaries.slips_of`` order)."""
    from .summaries import slips_of
    from .t4 import year_constants

    editions: dict[str, Any] = {}
    found: list[Violation] = []
    for slip in slips_of(slip_year, SlipType.T4):
        if slip.province not in editions:
            editions[slip.province] = year_constants(slip_year.tax_year, slip.province)
        found.extend(check_slip(slip, editions[slip.province]))
    return found
