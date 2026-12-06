"""CPP / QPP contributions (N-04-T05 base, T06 second additional, T08 Quebec), CRA T4127 Option 1.

The plan is the one of the constants: **QPP / QPP2 for Quebec employment, CPP / CPP2 elsewhere**
(N-01 ``PayrollConstants.pension``); every rate, exemption and maximum comes from there.

Base contribution (T4127 *C*; *QC* for Quebec)::

    C = lesser of  (max × PM ÷ 12) − D
                   rate × (PI − basic exemption ÷ P)          (0 when negative)

- *PI* — pensionable earnings of the period; *P* — pay periods a year; the basic exemption of
  the period is ``exemption ÷ P`` with the third decimal **dropped** (T4127 rounding rule and
  Table 6.1: 3,500 ÷ 26 = 134.61), the same all year; *D* — the plan's
  contributions year to date with this employer; *PM* — months pensionable in the year (age 18 /
  70 — QPP 73 — CPT30 election, disability: ``inputs.pension_status``); the pro-rated maximum is
  rounded to the cent;
- no contribution when the worker doesn't contribute on the pay date (under or over age,
  election, disability, contractor) — the reason is in the trace;
- the employer contributes the same amount;
- the contribution is rounded half up to the cent (ADR-0016). When the room left under the
  maximum is the smaller amount, the maximum is **reached** this period (``maxima_reached``).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from numo9.payroll.constants import PayrollConstants

from .dto import MONTHS_IN_YEAR, ZERO, CalcInput, cents, cents_down, floor0
from .trace import CPP, QPP, Trace, money, number

REF = "T4127 Option 1 — "


@dataclass(frozen=True)
class Amount:
    """A contribution of the period: employee, employer and whether the maximum was reached."""

    employee: Decimal = ZERO
    employer: Decimal = ZERO
    max_reached: bool = False


def plan_step(constants: PayrollConstants) -> str:
    return QPP if constants.pension.plan == "QPP" else CPP


def pro_rated(maximum: Decimal, months: int) -> Decimal:
    """``maximum × PM ÷ 12`` to the cent (the whole maximum for a full year)."""
    if months >= MONTHS_IN_YEAR:
        return maximum
    return cents(maximum * Decimal(months) / Decimal(MONTHS_IN_YEAR))


def base_contribution(inputs: CalcInput, constants: PayrollConstants, trace: Trace) -> Amount:
    """T4127 *C* (or *QC*) — module docstring."""
    plan = constants.pension
    step = plan_step(constants)
    name = "QC" if step == QPP else "C"
    label = "QPP" if step == QPP else "CPP"
    exemptions = inputs.exemptions
    if not exemptions.contributes_to_pension:
        trace.add(
            step,
            name,
            ZERO,
            f"{REF}{name} ({label} contribution)",
            working=exemptions.pension_exempt_reason,
            note=f"payroll.calc.pension_exempt.{exemptions.pension_exempt_reason}",
        )
        return Amount()
    pi = trace.add(step, "PI", inputs.gross.pensionable, f"{REF}PI (pensionable earnings)")
    p = Decimal(inputs.periods)
    months = trace.add(step, "PM", exemptions.pensionable_months, f"{REF}PM (pensionable months)")
    ytd = inputs.ytd.qpp if step == QPP else inputs.ytd.cpp
    d = trace.add(step, "D", ytd, f"{REF}D ({label} contributions year to date)")
    maximum = trace.add(
        step,
        "max",
        pro_rated(plan.max_contribution, months),
        f"{label} maximum contribution × PM ÷ 12",
        working=f"{money(plan.max_contribution)} × {months} ÷ {MONTHS_IN_YEAR}",
    )
    exemption = trace.add(
        step,
        "exemption",
        cents_down(plan.basic_exemption / p),
        f"{REF}basic exemption ÷ P (third decimal dropped)",
        working=f"{money(plan.basic_exemption)} ÷ {inputs.periods}",
    )
    room = trace.add(step, "room", floor0(maximum - d), f"{label} maximum − D")
    on_earnings = trace.add(
        step,
        "rate_x_earnings",
        cents(floor0(plan.rate * (pi - exemption))),
        f"{REF}{label} rate × (PI − basic exemption ÷ P)",
        working=f"{number(plan.rate)} × ({money(pi)} − {money(exemption)})",
    )
    reached = room <= on_earnings and (room > 0 or d >= maximum)
    amount = min(room, on_earnings)
    trace.add(
        step,
        name,
        amount,
        f"{REF}{name} ({label} contribution) = lesser of room and rate × earnings",
        note=f"payroll.calc.{step}_max_reached" if reached else "",
    )
    trace.add(step, f"{name}_employer", amount, f"{label} employer contribution = {name}")
    return Amount(amount, amount, reached)
