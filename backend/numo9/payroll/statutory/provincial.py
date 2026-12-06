"""Provincial / territorial and Quebec income tax — **the seam for N-04-T12 … T16** (ADR-0016).

``provincial_tax(inputs, constants, contributions, federal, trace) -> ProvincialTax`` is what the
engine calls after the federal tax. The provincial work replaces the body of this module only
(the signature and the DTOs are fixed by ADR-0016):

- read *A* from ``federal.a`` (the same annual taxable income, T4127 step 1 — Quebec uses its own
  TP-1015.F income from ``inputs``), the province's brackets *V* / *KP* and constants from
  ``constants.provincial_brackets`` / ``constants.provincial`` (data, never literals), the claim
  from ``inputs.td1.provincial``, CPP / EI / QPIP from ``contributions``;
- write each variable to ``trace`` under step ``trace.PROVINCIAL``;
- return *T2* (annual), the per-pay amount rounded with ``dto.cents`` (ADR-0016 rounding policy),
  ``code`` = ``quebec_tax`` for Quebec (Revenu Québec) else ``provincial_tax``, and the
  jurisdiction-specific variables in ``details`` (T4, V1, V2, S, KP, K1P …).

Until then it returns no tax, with the warning ``payroll.calc.provincial_pending``.
"""

from __future__ import annotations

from numo9.payroll.constants import PayrollConstants

from .dto import (
    PROVINCIAL_TAX,
    QUEBEC_TAX,
    ZERO,
    CalcInput,
    Contributions,
    FederalTax,
    ProvincialTax,
)
from .trace import PROVINCIAL, Trace

PENDING = "payroll.calc.provincial_pending"
FORMULA = "T4127 Option 1 — T2 (annual provincial tax)"


def provincial_tax(
    inputs: CalcInput,
    constants: PayrollConstants,
    contributions: Contributions,
    federal: FederalTax,
    trace: Trace,
) -> ProvincialTax:
    """The provincial tax of the period (module docstring) — not built yet: no tax."""
    trace.add(PROVINCIAL, "T2", ZERO, FORMULA, note=PENDING)
    return ProvincialTax(
        jurisdiction=inputs.province,
        code=QUEBEC_TAX if inputs.quebec else PROVINCIAL_TAX,
        warnings=(PENDING,),
    )
