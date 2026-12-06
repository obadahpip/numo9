"""EI premiums (N-04-T07) and QPIP premiums (N-04-T08), CRA T4127 Option 1.

EI (T4127 *EI*)::

    EI = lesser of  max premium − D1
                    rate × IE                               (rounded to the cent)

- *IE* — insurable earnings of the period; *D1* — EI premiums year to date with this employer;
  the rate and maximum are the edition's — the **Quebec** rate and maximum for Quebec employment
  (N-01 ``PayrollConstants.ei``); the maximum is rate × MIE, so insurable earnings above the MIE
  pay nothing;
- **EI-exempt** (an owner with more than 40 % of the voting shares, a contractor): nothing,
  employee or employer;
- **employer** premium = multiplier × the employee premium, rounded: the edition's multiplier
  (1.4) or the organisation's reduced rate (``inputs.ei_employer_multiplier``).

QPIP (Quebec employment only)::

    PPIP     = lesser of  max employee premium − YTD PPIP,  employee rate × QPIP-insurable
    employer = lesser of  max employer premium − YTD employer, employer rate × QPIP-insurable

QPIP is not EI: an EI-exempt owner still pays QPIP; only a worker paid without withholding (N-11
contractor treatment) pays none.
"""

from __future__ import annotations

from decimal import Decimal

from numo9.payroll.constants import PayrollConstants

from .dto import ZERO, CalcInput, cents, floor0
from .pension import REF, Amount
from .trace import EI, QPIP, Trace, money, number


def ei_premium(inputs: CalcInput, constants: PayrollConstants, trace: Trace) -> Amount:
    """T4127 *EI* and the employer premium — module docstring."""
    plan = constants.ei
    exemptions = inputs.exemptions
    if not exemptions.pays_ei:
        reason = "ei_exempt" if exemptions.ei_exempt else "not_withheld"
        trace.add(EI, "EI", ZERO, f"{REF}EI (EI premium)", note=f"payroll.calc.{reason}")
        return Amount()
    ie = trace.add(EI, "IE", inputs.gross.insurable, f"{REF}IE (insurable earnings)")
    d1 = trace.add(EI, "D1", inputs.ytd.ei, f"{REF}D1 (EI premiums year to date)")
    trace.add(EI, "MIE", plan.mie, "Maximum insurable earnings")
    room = trace.add(
        EI,
        "room",
        cents(floor0(plan.max_premium - d1)),
        "EI maximum premium − D1",
        working=f"{money(plan.max_premium)} − {money(d1)}",
    )
    on_earnings = trace.add(
        EI,
        "rate_x_earnings",
        cents(floor0(plan.rate * ie)),
        f"{REF}EI rate × IE",
        working=f"{number(plan.rate)} × {money(ie)}",
    )
    reached = room <= on_earnings and (room > 0 or d1 >= plan.max_premium)
    premium = trace.add(
        EI,
        "EI",
        min(room, on_earnings),
        f"{REF}EI (EI premium) = lesser of room and rate × IE",
        note="payroll.calc.ei_max_reached" if reached else "",
    )
    multiplier: Decimal = inputs.ei_employer_multiplier or plan.employer_multiplier
    employer = trace.add(
        EI,
        "EI_employer",
        cents(multiplier * premium),
        "Employer EI premium = multiplier × EI",
        working=f"{number(multiplier)} × {money(premium)}",
        note="payroll.calc.ei_reduced_rate" if inputs.ei_employer_multiplier else "",
    )
    return Amount(premium, employer, reached)


def qpip_premium(inputs: CalcInput, constants: PayrollConstants, trace: Trace) -> Amount:
    """QPIP employee and employer premiums (Quebec only) — module docstring."""
    plan = constants.qpip
    if plan is None:
        return Amount()
    if not inputs.exemptions.withhold_ei:
        trace.add(QPIP, "PPIP", ZERO, "QPIP premium", note="payroll.calc.not_withheld")
        return Amount()
    earnings = trace.add(
        QPIP, "QIE", inputs.gross.qpip_insurable, "QPIP-insurable earnings of the period"
    )
    ytd = inputs.ytd
    room = trace.add(
        QPIP, "room", cents(floor0(plan.max_employee - ytd.qpip)), "QPIP maximum − YTD"
    )
    on_earnings = trace.add(
        QPIP,
        "rate_x_earnings",
        cents(floor0(plan.employee_rate * earnings)),
        "QPIP employee rate × QPIP-insurable earnings",
        working=f"{number(plan.employee_rate)} × {money(earnings)}",
    )
    reached = room <= on_earnings and (room > 0 or ytd.qpip >= plan.max_employee)
    employee = trace.add(
        QPIP,
        "PPIP",
        min(room, on_earnings),
        "QPIP premium = lesser of room and rate × earnings",
        note="payroll.calc.qpip_max_reached" if reached else "",
    )
    employer_room = cents(floor0(plan.max_employer - ytd.qpip_employer))
    employer = trace.add(
        QPIP,
        "PPIP_employer",
        min(employer_room, cents(floor0(plan.employer_rate * earnings))),
        "QPIP employer premium = lesser of room and employer rate × earnings",
        working=f"{number(plan.employer_rate)} × {money(earnings)}",
    )
    return Amount(employee, employer, reached)
