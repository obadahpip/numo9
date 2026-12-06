"""Federal income tax (N-04-T09 … T11), CRA T4127 Option 1 — every figure from the edition.

**Step 1 — annual taxable income** (T09)::

    A = P × (I − F − F2 − F5A − U1) − HD − F1                  (0 when negative)

*I* gross taxable remuneration of the period (before pre-tax deductions), *F* RPP / RRSP
deducted at source, *F2* support payments deducted at source, *U1* union dues, *HD* annual
prescribed-zone deduction, *F1* annual deductions authorised by a tax services office, and the
CPP / QPP enhancement deduction::

    F5  = C × (rate − base rate) ÷ rate + C2                (QPP: QC and QPP2 for Quebec)
    F5A = F5 × (PI − B1) ÷ PI                               (B1: the non-periodic part)

**Step 2 — basic federal tax** (T10)::

    T3 = R × A − K − K1 − K2 − K3 − K4                       (0 when negative)

- *R*, *K* — the federal bracket holding *A*;
- *K1* = lowest rate × *TC*: claim code 0 → 0; claim code 1 (or no TD1: the default) → *BPAF*,
  the basic personal amount for *NI* = *A* + *HD* (``bpaf_max`` up to ``bpaf_phaseout_start``,
  falling linearly to ``bpaf_min`` at ``bpaf_phaseout_end``); another code → its *TC*;
- *K2* = lowest rate × [min(P × C × base rate ÷ rate, base maximum × PM ÷ 12) + min(P × EI, EI
  maximum)] — and for Quebec + min(P × PPIP, QPIP maximum) (*K2Q*). The base maximum is the base
  rate × (YMPE − basic exemption), rounded to the cent;
- *K3* = lowest rate × other credits authorised (annual);
- *K4* = lesser of lowest rate × *A* and lowest rate × CEA (Canada employment amount).

The **lowest rate** is the rate of the first federal bracket.

**Step 3 — federal tax payable and per pay** (T11)::

    LCF = lesser of lcf_max and lcf_rate × LSVCC shares withheld this pay
    T1  = T3 − LCF                     (Quebec: T3 − LCF − abatement × T3)   (0 when negative)
    per pay = T1 ÷ P, rounded half up to the cent; + L (additional tax asked on the TD1)

No federal tax when the worker isn't withheld from (contractor); with a federal TD1 marked exempt
(claim code E) no tax per pay is deducted (*L*, if asked, still is).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from numo9.payroll.constants import Bracket, PayrollConstants

from .dto import ZERO, CalcInput, Contributions, FederalTax, cents, floor0
from .rounding import money_out
from .trace import FEDERAL, Trace, money, number

REF = "T4127 Option 1 — "


@dataclass(frozen=True)
class AnnualIncome:
    a: Decimal
    f5: Decimal
    f5a: Decimal


def enhancement_share(constants: PayrollConstants) -> Decimal:
    """(rate − base rate) ÷ rate of the plan: the enhanced part of a CPP / QPP contribution."""
    plan = constants.pension
    if plan.base_rate is None:
        from django.utils.translation import gettext as _

        from numo9.payroll.models import PayrollError

        raise PayrollError.on(
            "edition",
            _("%(edition)s has no %(figure)s.")
            % {"edition": constants.edition_name, "figure": f"{plan.plan} base_rate"},
            "payroll.constants.missing",
        )
    return (plan.rate - plan.base_rate) / plan.rate


def annual_income(
    inputs: CalcInput, constants: PayrollConstants, paid: Contributions, trace: Trace
) -> AnnualIncome:
    """T4127 step 1 — *A* (module docstring)."""
    g, d = inputs.gross, inputs.deductions
    p = trace.add(FEDERAL, "P", inputs.periods, f"{REF}P (pay periods in the year)")
    i = trace.add(FEDERAL, "I", g.taxable_federal, f"{REF}I (gross taxable remuneration)")
    f = trace.add(FEDERAL, "F", d.rpp_rrsp, f"{REF}F (RPP / RRSP deducted at source)")
    f2 = trace.add(FEDERAL, "F2", d.alimony, f"{REF}F2 (support payments deducted)")
    u1 = trace.add(FEDERAL, "U1", d.union_dues, f"{REF}U1 (union dues)")
    share = enhancement_share(constants)
    f5 = trace.add(
        FEDERAL,
        "F5",
        paid.pension * share + paid.pension2,
        f"{REF}F5 (CPP / QPP enhancement deduction) = C × (rate − base rate) ÷ rate + C2",
        working=f"{money(paid.pension)} × {number(share.quantize(Decimal('0.000001')))} + "
        f"{money(paid.pension2)}",
    )
    pi = g.pensionable
    f5a = trace.add(
        FEDERAL,
        "F5A",
        f5 * (pi - g.bonus) / pi if pi > 0 else ZERO,
        f"{REF}F5A = F5 × (PI − B1) ÷ PI",
    )
    hd = trace.add(FEDERAL, "HD", d.prescribed_zone, f"{REF}HD (prescribed zone, annual)")
    f1 = trace.add(FEDERAL, "F1", d.authorised, f"{REF}F1 (authorised deductions, annual)")
    npa = inputs.non_periodic_annual
    if npa:
        trace.add(
            FEDERAL,
            "B_annual",
            npa,
            f"{REF}non-periodic payments added to A (bonus method) = B1 + B − F3 − F5B",
        )
    a = trace.add(
        FEDERAL,
        "A",
        floor0(Decimal(p) * (i - f - f2 - f5a - u1) + npa - hd - f1),
        f"{REF}A (annual taxable income) = P × (I − F − F2 − F5A − U1) − HD − F1"
        + (" + non-periodic payments" if npa else ""),
        working=f"{p} × ({money(i)} − {money(f)} − {money(f2)} − {money(f5a)} − {money(u1)})"
        + (f" + {money(npa)}" if npa else "")
        + f" − {money(hd)} − {money(f1)}",
    )
    return AnnualIncome(a, f5, f5a)


# ---- step 2: basic federal tax (T10) -------------------------------------------------------------


@dataclass(frozen=True)
class BasicTax:
    ni: Decimal
    r: Decimal
    k: Decimal
    tc: Decimal
    k1: Decimal
    k2: Decimal
    k3: Decimal
    k4: Decimal
    t3: Decimal


def lowest_rate(constants: PayrollConstants) -> Decimal:
    """The rate of the first federal bracket — the rate of the non-refundable credits."""
    return min(constants.federal_brackets, key=lambda b: b.lower).rate


def bracket_for(brackets: tuple[Bracket, ...], amount: Decimal) -> Bracket:
    """The bracket holding ``amount`` (its lower bound ≤ amount; the brackets are contiguous)."""
    ordered = sorted(brackets, key=lambda b: b.lower)
    found = ordered[0]
    for row in ordered:
        if amount >= row.lower:
            found = row
    return found


def bpaf(constants: PayrollConstants, ni: Decimal) -> Decimal:
    """The federal basic personal amount for net income *NI* (T4127 BPAF)."""
    start, end = constants.bpaf_phaseout_start, constants.bpaf_phaseout_end
    high, low = constants.bpaf_max, constants.bpaf_min
    if start is None or end is None or ni <= start:
        return high
    if ni >= end:
        return low
    return high - (ni - start) * (high - low) / (end - start)


def claim_amount(inputs: CalcInput, constants: PayrollConstants, ni: Decimal) -> Decimal:
    """*TC*: claim code 0 → 0; code 1 or no TD1 → the BPAF for *NI*; otherwise the code's TC
    (or the amount itself for code X)."""
    claim = inputs.td1.federal
    if claim.code == "0":
        return ZERO
    if claim.code == "1" or claim.defaulted:
        return bpaf(constants, ni)
    return claim.tc


def base_maximum(constants: PayrollConstants, months: int) -> Decimal:
    """Base CPP / QPP maximum for *K2*: base rate × (YMPE − basic exemption) × PM ÷ 12, to the
    cent."""
    from .pension import pro_rated

    plan = constants.pension
    base_rate = plan.base_rate if plan.base_rate is not None else plan.rate
    return pro_rated(cents(base_rate * (plan.ympe - plan.basic_exemption)), months)


def basic_tax(
    inputs: CalcInput,
    constants: PayrollConstants,
    paid: Contributions,
    income: AnnualIncome,
    trace: Trace,
) -> BasicTax:
    """T4127 step 2 — *T3* (module docstring)."""
    a = income.a
    p = Decimal(inputs.periods)
    rate = trace.add(FEDERAL, "lowest_rate", lowest_rate(constants), "Lowest federal rate")
    row = bracket_for(constants.federal_brackets, a)
    r = trace.add(FEDERAL, "R", row.rate, f"{REF}R (federal rate for A)")
    k = trace.add(FEDERAL, "K", row.constant, f"{REF}K (federal constant for A)")
    ni = trace.add(FEDERAL, "NI", a + inputs.deductions.prescribed_zone, f"{REF}NI = A + HD")
    claim = inputs.td1.federal
    tc = trace.add(
        FEDERAL,
        "TC",
        claim_amount(inputs, constants, ni),
        f"{REF}TC (federal claim amount; claim code 1 = BPAF for NI)",
        working=f"claim code {claim.code}"
        + (" (no TD1: basic personal amount)" if claim.defaulted else ""),
    )
    k1 = trace.add(FEDERAL, "K1", rate * tc, f"{REF}K1 = lowest rate × TC")
    # K2 (K2Q for Quebec): credits for the base CPP / QPP, EI (and QPIP) of the year.
    plan = constants.pension
    share = (plan.base_rate / plan.rate) if plan.base_rate is not None else Decimal(1)
    pension_cap = trace.add(
        FEDERAL,
        "K2_pension_max",
        base_maximum(constants, inputs.exemptions.pensionable_months),
        "Base CPP / QPP maximum × PM ÷ 12",
    )
    pension_part = min(p * paid.pension * share, pension_cap)
    ei_part = min(p * paid.ei, constants.ei.max_premium)
    qpip_part = ZERO
    if constants.qpip is not None:
        qpip_part = min(p * paid.qpip, constants.qpip.max_employee)
    k2 = trace.add(
        FEDERAL,
        "K2Q" if constants.quebec else "K2",
        rate * (pension_part + ei_part + qpip_part),
        f"{REF}K2 = lowest rate × [min(P × C × base rate ÷ rate, base max) + min(P × EI, EI max)"
        + (" + min(P × PPIP, QPIP max)]" if constants.quebec else "]"),
        working=f"{number(rate)} × ({money(pension_part)} + {money(ei_part)}"
        + (f" + {money(qpip_part)})" if constants.quebec else ")"),
    )
    k3 = trace.add(
        FEDERAL,
        "K3",
        rate * inputs.deductions.other_credits,
        f"{REF}K3 = lowest rate × other authorised credits",
    )
    cea = constants.canada_employment_amount
    k4 = trace.add(
        FEDERAL,
        "K4",
        min(rate * a, rate * cea),
        f"{REF}K4 = lesser of lowest rate × A and lowest rate × CEA",
        working=f"min({number(rate)} × {money(a)}, {number(rate)} × {money(cea)})",
    )
    t3 = trace.add(
        FEDERAL,
        "T3",
        floor0(r * a - k - k1 - k2 - k3 - k4),
        f"{REF}T3 (basic federal tax) = R × A − K − K1 − K2 − K3 − K4",
        working=f"{number(r)} × {money(a)} − {money(k)} − {money(k1)} − {money(k2)} − "
        f"{money(k3)} − {money(k4)}",
    )
    return BasicTax(ni, r, k, tc, k1, k2, k3, k4, t3)


# ---- step 3: federal tax payable and per pay (T11) -----------------------------------------------


def _misc(constants: PayrollConstants, code: str) -> Decimal:
    value = constants.federal_misc.get(code)
    if value is None:
        from django.utils.translation import gettext as _

        from numo9.payroll.models import PayrollError

        raise PayrollError.on(
            "edition",
            _("%(edition)s has no %(figure)s.")
            % {"edition": constants.edition_name, "figure": code},
            "payroll.constants.missing",
        )
    return value


def labour_credit(inputs: CalcInput, constants: PayrollConstants, trace: Trace) -> Decimal:
    """*LCF* = lesser of ``lcf_max`` and ``lcf_rate`` × LSVCC shares withheld this pay."""
    shares = inputs.deductions.lsvcc
    if shares <= 0:
        return trace.add(FEDERAL, "LCF", ZERO, f"{REF}LCF (labour-sponsored funds credit)")
    rate, maximum = _misc(constants, "lcf_rate"), _misc(constants, "lcf_max")
    return trace.add(
        FEDERAL,
        "LCF",
        min(maximum, rate * shares),
        f"{REF}LCF = lesser of the maximum and the rate × LSVCC shares withheld",
        working=f"min({money(maximum)}, {number(rate)} × {money(shares)})",
    )


def federal_tax(
    inputs: CalcInput, constants: PayrollConstants, paid: Contributions, trace: Trace
) -> FederalTax:
    """The federal tax of the period: steps 1–3 (module docstring)."""
    if not inputs.exemptions.withhold_tax:
        trace.add(FEDERAL, "T", ZERO, "Federal tax", note="payroll.calc.not_withheld")
        return FederalTax()
    income = annual_income(inputs, constants, paid, trace)
    basic = basic_tax(inputs, constants, paid, income, trace)
    lcf = labour_credit(inputs, constants, trace)
    abatement = ZERO
    if constants.quebec:
        abatement = trace.add(
            FEDERAL,
            "abatement",
            constants.quebec_abatement * basic.t3,
            f"{REF}Quebec abatement = {number(constants.quebec_abatement)} × T3",
        )
    t1 = trace.add(
        FEDERAL,
        "T1",
        floor0(basic.t3 - lcf - abatement),
        f"{REF}T1 (annual federal tax) = T3 − LCF"
        + (" − Quebec abatement" if constants.quebec else ""),
        working=f"{money(basic.t3)} − {money(lcf)}"
        + (f" − {money(abatement)}" if constants.quebec else ""),
    )
    claim = inputs.td1.federal
    exempt = claim.exempt or claim.code == "E"
    per_period = trace.add(
        FEDERAL,
        "T1_per_period",
        ZERO if exempt else cents(t1 / Decimal(inputs.periods)),
        f"{REF}federal tax per pay = T1 ÷ P (rounded to the cent)",
        working=f"{money(t1)} ÷ {inputs.periods}",
        note="payroll.calc.td1_exempt" if exempt else "",
    )
    additional = trace.add(
        FEDERAL,
        "L",
        money_out(inputs.td1.additional_tax),
        f"{REF}L (additional tax per pay, TD1)",
    )
    trace.add(FEDERAL, "federal_tax", per_period + additional, "Federal tax of the period")
    return FederalTax(
        a=income.a,
        ni=basic.ni,
        r=basic.r,
        k=basic.k,
        tc=basic.tc,
        k1=basic.k1,
        k2=basic.k2,
        k3=basic.k3,
        k4=basic.k4,
        f5a=income.f5a,
        t3=basic.t3,
        lcf=lcf,
        abatement=abatement,
        t1=t1,
        per_period=per_period,
        additional=additional,
    )
