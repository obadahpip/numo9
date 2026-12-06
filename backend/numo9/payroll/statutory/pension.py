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
- a non-periodic payment paid on its own (bonus method, T17: ``paid_separately``) gets no basic
  exemption — the regular pays of the year used it;
- the contribution is rounded half up to the cent (ADR-0016). When the room left under the
  maximum is the smaller amount, the maximum is **reached** this period (``maxima_reached``).

Second additional contribution (T4127 *C2*; QPP2 for Quebec)::

    W  = greater of  PIYTD  and  YMPE × PM ÷ 12
    C2 = lesser of  (second max × PM ÷ 12) − D2
                    (PIYTD + PI − W) × second rate           (0 when negative)

*PIYTD* — pensionable earnings year to date with this employer; *D2* — second additional
contributions year to date. Nothing is due until YTD earnings pass the YMPE; in the period they
cross it only the part above is assessed; the maximum (= second rate × (YAMPE − YMPE)) stops it
at the YAMPE. The employer contributes the same amount; the same exemptions apply.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from numo9.payroll.constants import PayrollConstants

from .dto import MONTHS_IN_YEAR, ZERO, CalcInput, cents, cents_down, floor0
from .trace import CPP, CPP2, QPP, QPP2, Trace, money, number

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


def other_plan_ytd(
    inputs: CalcInput,
    constants: PayrollConstants,
    trace: Trace,
    step: str,
    own: Decimal,
    *,
    second: bool,
) -> Decimal:
    """N-04-T20 — a worker who moved into or out of Quebec this year with this employer: the
    other plan's contributions year to date count toward this plan's maximum, converted by the
    rates (T4127 "moves from Quebec": C = max − [DQ × CPP rate ÷ QPP rate + D]; the move into
    Quebec mirrors it, D × QPP rate ÷ CPP rate — Revenu Québec, client to confirm). Returns *D*
    (or *D2*) including the converted amount, to the cent."""
    other = constants.pension.plan != "QPP"
    ytd = inputs.ytd
    paid_by_plan = {(True, True): ytd.qpp2, (True, False): ytd.qpp}
    paid_by_plan.update({(False, True): ytd.cpp2, (False, False): ytd.cpp})
    paid = paid_by_plan[(other, second)]
    plan, other_plan = constants.pension, constants.other_pension
    if paid <= 0 or other_plan is None:
        return own
    rate, other_rate = (
        (plan.second_rate, other_plan.second_rate) if second else (plan.rate, other_plan.rate)
    )
    converted = trace.add(
        step,
        "D2_other" if second else "D_other",
        cents(paid * rate / other_rate),
        f"{REF}{other_plan.plan}{'2' if second else ''} contributions YTD (province change) × "
        f"{plan.plan} rate ÷ {other_plan.plan} rate",
        working=f"{money(paid)} × {number(rate)} ÷ {number(other_rate)}",
        note="payroll.calc.pension_plan_change",
    )
    return trace.add(
        step,
        "D2_total" if second else "D_total",
        own + converted,
        f"{plan.plan} contributions YTD counted toward the maximum",
    )


def paid_separately(inputs: CalcInput) -> bool:
    """A bonus-method line holding only the non-periodic payment (no regular pay with it): T4127
    applies no basic exemption to it — the exemption was used by the regular pays."""
    g = inputs.gross
    return inputs.flags.bonus_method and g.bonus > 0 and g.periodic_taxable <= 0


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
    d = other_plan_ytd(inputs, constants, trace, step, d, second=False)
    maximum = trace.add(
        step,
        "max",
        pro_rated(plan.max_contribution, months),
        f"{label} maximum contribution × PM ÷ 12",
        working=f"{money(plan.max_contribution)} × {months} ÷ {MONTHS_IN_YEAR}",
    )
    if paid_separately(inputs):
        exemption = trace.add(
            step,
            "exemption",
            ZERO,
            f"{REF}no basic exemption on a non-periodic payment paid separately",
            note="payroll.calc.bonus_no_exemption",
        )
    else:
        exemption = trace.add(
            step,
            "exemption",
            cents_down(plan.basic_exemption / p),
            f"{REF}basic exemption ÷ P (third decimal dropped)",
            working=f"{money(plan.basic_exemption)} ÷ {inputs.periods}",
        )
    room = trace.add(step, "room", cents(floor0(maximum - d)), f"{label} maximum − D")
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


def second_step(constants: PayrollConstants) -> str:
    return QPP2 if constants.pension.plan == "QPP" else CPP2


def second_contribution(inputs: CalcInput, constants: PayrollConstants, trace: Trace) -> Amount:
    """T4127 *C2* (CPP2 or QPP2) — module docstring."""
    plan = constants.pension
    step = second_step(constants)
    label = "QPP2" if step == QPP2 else "CPP2"
    exemptions = inputs.exemptions
    if not exemptions.contributes_to_pension:
        trace.add(
            step,
            "C2",
            ZERO,
            f"{REF}C2 ({label} contribution)",
            working=exemptions.pension_exempt_reason,
            note=f"payroll.calc.pension_exempt.{exemptions.pension_exempt_reason}",
        )
        return Amount()
    months = exemptions.pensionable_months
    pi = inputs.gross.pensionable
    piytd = trace.add(step, "PIYTD", inputs.ytd.pensionable, f"{REF}PIYTD (pensionable YTD)")
    ympe = plan.ympe * Decimal(months) / Decimal(MONTHS_IN_YEAR)
    w = trace.add(
        step,
        "W",
        max(piytd, ympe),
        f"{REF}W = greater of PIYTD and YMPE × PM ÷ 12",
        working=f"max({money(piytd)}, {money(plan.ympe)} × {months} ÷ {MONTHS_IN_YEAR})",
    )
    d2 = trace.add(
        step,
        "D2",
        inputs.ytd.qpp2 if step == QPP2 else inputs.ytd.cpp2,
        f"{REF}D2 ({label} contributions year to date)",
    )
    d2 = other_plan_ytd(inputs, constants, trace, step, d2, second=True)
    maximum = trace.add(
        step,
        "max",
        pro_rated(plan.second_max_contribution, months),
        f"{label} maximum contribution × PM ÷ 12",
    )
    room = trace.add(step, "room", cents(floor0(maximum - d2)), f"{label} maximum − D2")
    on_earnings = trace.add(
        step,
        "rate_x_earnings",
        cents(floor0((piytd + pi - w) * plan.second_rate)),
        f"{REF}(PIYTD + PI − W) × {label} rate",
        working=f"({money(piytd)} + {money(pi)} − {money(w)}) × {number(plan.second_rate)}",
    )
    reached = room <= on_earnings and (room > 0 or d2 >= maximum)
    amount = min(room, on_earnings)
    trace.add(
        step,
        "C2",
        amount,
        f"{REF}C2 ({label} contribution) = lesser of room and rate × earnings above W",
        note=f"payroll.calc.{step}_max_reached" if reached else "",
    )
    trace.add(step, "C2_employer", amount, f"{label} employer contribution = C2")
    return Amount(amount, amount, reached)
