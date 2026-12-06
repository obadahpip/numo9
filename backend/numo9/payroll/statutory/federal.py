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

No federal tax when the worker isn't withheld from (contractor) or the federal TD1 says exempt
(claim code E).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from numo9.payroll.constants import PayrollConstants

from .dto import ZERO, CalcInput, Contributions, floor0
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
    a = trace.add(
        FEDERAL,
        "A",
        floor0(Decimal(p) * (i - f - f2 - f5a - u1) - hd - f1),
        f"{REF}A (annual taxable income) = P × (I − F − F2 − F5A − U1) − HD − F1",
        working=f"{p} × ({money(i)} − {money(f)} − {money(f2)} − {money(f5a)} − {money(u1)})"
        f" − {money(hd)} − {money(f1)}",
    )
    return AnnualIncome(a, f5, f5a)
