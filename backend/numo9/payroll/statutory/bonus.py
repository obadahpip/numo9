"""Bonus / lump-sum (non-periodic) method (N-04-T17), CRA T4127 Option 1 — tax on non-periodic
payments (bonus, retroactive pay increase, vacation pay payout, other lump sums).

Used when the run is flagged for the bonus method (``offcycle.calculation_flags(run)``:
bonus and termination runs by default, ``tax_method`` set explicitly otherwise) and the line has
a non-periodic payment *B* (``gross.bonus``). The tax on the payment is the difference of the
annual tax with and without it, all else equal::

    A (without) = P × (I − F − F2 − F5A − U1) + B1 − F5B YTD − HD − F1
    A (with)    = A (without) + B − F3 − F5B
    tax on B    = [T1 + T2 on A (with)] − [T1 + T2 on A (without)]   (federal and provincial
                  separately, each 0 when negative, each rounded half up to the cent)

- *I*, *F* — the worker's **regular** remuneration per pay and its RPP / RRSP deductions: the
  periodic part of the line when it has one, else the regular pay assembled for the bonus
  (``gross.regular_taxable`` / ``regular_pre_tax``: the latest regular pay of the year, or the
  worker's pay record — ``inputs.regular_pay``);
- *B1* — non-periodic payments earlier in the year with this employer (``ytd.non_periodic``);
  *F5B YTD* — the enhancement deductions on them (``ytd.f5b``);
- *B* — the payment; *F3* — RPP / RRSP and union dues deducted from it (the line's pre-tax
  deductions when the line holds only the payment); *F5B* = F5 × B ÷ PI — the CPP / QPP
  enhancement deduction on it;
- the credits (*K1* … *K4*, *K1P* …) are the same in both: worked out on the regular pay, with
  the CPP / QPP and EI of a regular pay for *K2* / *K2P*;
- Quebec: the same difference on Revenu Québec's *I* (``non_periodic_annual_provincial``).

CPP / QPP, EI and QPIP on the payment are deducted as usual on the line, except that a payment
paid on its own gets no CPP / QPP basic exemption (``pension.paid_separately``). When the line also
carries a periodic part, its periodic tax (T1 ÷ P, T2 ÷ P on the regular pay alone) is added. *L*
(additional tax on the TD1) is added once. Every step is written to the trace (step ``bonus``),
and the "with" evaluation's variables under ``federal`` / ``provincial``.
"""

from __future__ import annotations

import dataclasses
from decimal import Decimal

from numo9.payroll.constants import PayrollConstants

from .dto import (
    YTD,
    ZERO,
    CalcInput,
    CalcResult,
    Contributions,
    FederalTax,
    GrossBases,
    ProvincialTax,
    RunFlags,
    cents,
    floor0,
)
from .federal import enhancement_share, federal_tax
from .trace import BONUS, Trace, money

REF = "T4127 Option 1 — non-periodic payments: "


def applies(inputs: CalcInput) -> bool:
    """The line is taxed with the bonus method."""
    return inputs.flags.bonus_method and inputs.gross.bonus > 0


def regular_input(inputs: CalcInput) -> CalcInput:
    """The line as one regular pay: the remuneration the payment is added to."""
    g, d = inputs.gross, inputs.deductions
    periodic = g.periodic_taxable
    if periodic > 0:
        i, ip = periodic, g.taxable_provincial - g.bonus
        f, fp = d.rpp_rrsp, d.rpp_rrsp_provincial
        u1, u1p = d.union_dues, d.union_dues_provincial
    else:
        i, ip = g.regular_taxable, g.regular_taxable_provincial
        f, fp = g.regular_pre_tax, g.regular_pre_tax_provincial
        u1 = u1p = ZERO
    return dataclasses.replace(
        inputs,
        flags=RunFlags(inputs.flags.run_type, inputs.flags.off_cycle, False),
        gross=GrossBases(
            taxable_federal=i,
            taxable_provincial=ip,
            pensionable=i,
            insurable=i,
            qpip_insurable=i if inputs.quebec else ZERO,
        ),
        deductions=dataclasses.replace(
            d,
            rpp_rrsp=f,
            rpp_rrsp_provincial=fp,
            union_dues=u1,
            union_dues_provincial=u1p,
            lsvcc=ZERO,
        ),
        td1=dataclasses.replace(inputs.td1, additional_tax=ZERO),
        ytd=YTD(tax_year=inputs.ytd.tax_year, employer=inputs.ytd.employer),
        non_periodic_annual=ZERO,
        non_periodic_annual_provincial=ZERO,
    )


def _f5b(inputs: CalcInput, constants: PayrollConstants, paid: Contributions) -> Decimal:
    """F5B = F5 × B ÷ PI — the enhancement deduction on the payment (F5 of the line)."""
    pi = inputs.gross.pensionable
    if pi <= 0:
        return ZERO
    f5 = paid.pension * enhancement_share(constants) + paid.pension2
    return f5 * min(inputs.gross.bonus, pi) / pi


def _taxes(
    inputs: CalcInput, constants: PayrollConstants, paid: Contributions, trace: Trace
) -> tuple[FederalTax, ProvincialTax]:
    from . import provincial

    federal = federal_tax(inputs, constants, paid, trace)
    return federal, provincial.provincial_tax(inputs, constants, paid, federal, trace)


def calculate(inputs: CalcInput, constants: PayrollConstants) -> CalcResult:
    """The line's deductions with the bonus method (module docstring)."""
    from .engine import contributions

    trace = Trace(constants.edition_id, constants.edition_name)
    paid = contributions(inputs, constants, trace)
    g, d = inputs.gross, inputs.deductions
    regular = regular_input(inputs)
    scratch = Trace(constants.edition_id, constants.edition_name)
    regular_paid = contributions(regular, constants, scratch)
    alone = g.periodic_taxable <= 0
    b = trace.add(BONUS, "B", g.bonus, f"{REF}B (non-periodic payment of this pay)")
    trace.add(BONUS, "I", regular.gross.taxable_federal, f"{REF}I (regular remuneration per pay)")
    b1 = trace.add(BONUS, "B1", inputs.ytd.non_periodic, f"{REF}B1 (non-periodic payments YTD)")
    f5b_ytd = trace.add(BONUS, "F5BYTD", inputs.ytd.f5b, f"{REF}F5B year to date")
    f3 = trace.add(
        BONUS,
        "F3",
        (d.rpp_rrsp + d.union_dues) if alone else ZERO,
        f"{REF}F3 (RPP / RRSP and union dues deducted from the payment)",
    )
    f3p = (d.rpp_rrsp_provincial + d.union_dues_provincial) if alone else ZERO
    f5b = trace.add(
        BONUS,
        "F5B",
        _f5b(inputs, constants, paid),
        f"{REF}F5B = F5 × B ÷ PI (CPP / QPP enhancement deduction on the payment)",
    )
    before = b1 - f5b_ytd
    without = dataclasses.replace(
        regular, non_periodic_annual=before, non_periodic_annual_provincial=before
    )
    with_payment = dataclasses.replace(
        regular,
        td1=inputs.td1,
        non_periodic_annual=before + b - f3 - f5b,
        non_periodic_annual_provincial=before + b - f3p - f5b,
    )
    federal_without, provincial_without = _taxes(without, constants, regular_paid, scratch)
    federal_with, provincial_with = _taxes(with_payment, constants, regular_paid, trace)
    trace.add(BONUS, "A_without", federal_without.a, f"{REF}A without the payment")
    trace.add(BONUS, "A_with", federal_with.a, f"{REF}A with the payment")
    exempt = inputs.td1.federal.exempt or inputs.td1.federal.code == "E"
    federal_bonus = trace.add(
        BONUS,
        "federal_tax_on_B",
        ZERO if exempt else cents(floor0(federal_with.t1 - federal_without.t1)),
        f"{REF}federal tax on B = T1 (with) − T1 (without)",
        working=f"{money(federal_with.t1)} − {money(federal_without.t1)}",
    )
    provincial_bonus = trace.add(
        BONUS,
        "provincial_tax_on_B",
        cents(floor0(provincial_with.t2 - provincial_without.t2)),
        f"{REF}provincial tax on B = T2 (with) − T2 (without)",
        working=f"{money(provincial_with.t2)} − {money(provincial_without.t2)}",
    )
    federal_periodic = provincial_periodic = ZERO
    if not alone:  # the regular pay on the same line: its periodic tax as well
        federal_regular, provincial_regular = _taxes(regular, constants, regular_paid, scratch)
        federal_periodic = trace.add(
            BONUS,
            "federal_tax_periodic",
            federal_regular.per_period,
            f"{REF}federal tax on the regular pay = T1 ÷ P",
        )
        provincial_periodic = trace.add(
            BONUS,
            "provincial_tax_periodic",
            provincial_regular.per_period,
            f"{REF}provincial tax on the regular pay = T2 ÷ P",
        )
    federal = dataclasses.replace(
        federal_with,
        f5b=f5b,
        per_period=federal_bonus + federal_periodic,
        bonus_tax=federal_bonus,
    )
    province = dataclasses.replace(
        provincial_with,
        per_period=provincial_bonus + provincial_periodic,
        bonus_tax=provincial_bonus,
    )
    trace.add(BONUS, "federal_tax", federal.total, "Federal tax of the period (bonus method)")
    trace.add(
        BONUS, "provincial_tax", province.total, "Provincial tax of the period (bonus method)"
    )
    warnings = tuple(dict.fromkeys([*inputs.warnings, *province.warnings]))
    return CalcResult(
        inputs=inputs,
        contributions=paid,
        federal=federal,
        provincial=province,
        trace=trace,
        edition_id=constants.edition_id,
        edition_name=constants.edition_name,
        warnings=warnings,
    )
