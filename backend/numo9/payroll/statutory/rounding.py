"""Rounding and the negative-tax floor (N-04-T18, ADR-0016 rounding policy) — the last step of
every calculation.

The formulas already round where the policy says (contributions once at their per-pay amount,
the per-pay income tax T1 ÷ P / T2 ÷ P, the CPP / QPP exemption per pay with the third decimal
dropped) and floor every negative result at 0. ``finalize(result)`` is the guard that makes the
promise hold for **every** amount a line receives, whatever path produced it (periodic or bonus
method, a TD1 additional amount, a Quebec additional amount typed with more decimals):

- each per-pay amount of ``Contributions``, ``FederalTax`` (``per_period``, ``additional``,
  ``bonus_tax``) and ``ProvincialTax`` (``per_period``, ``additional``, ``bonus_tax``) is a
  ``Decimal`` rounded **half up to the cent** — never banker's rounding, never float;
- none is negative: a negative amount becomes 0 (T4127 "if the result is negative, use 0");
- annual intermediates (*A*, *T3*, *T1*, *T2* …) keep their full precision — only what is
  deducted is rounded.

An amount changed by the guard is written to the trace (step ``inputs``, note
``payroll.calc.rounded`` or ``payroll.calc.negative_floored``) — with correct formulas the guard
changes nothing, and the property tests (tests/test_payroll_calc_rounding.py) check exactly that.
"""

from __future__ import annotations

import dataclasses
from decimal import Decimal
from typing import Any

from .dto import ZERO, CalcResult, cents

CONTRIBUTION_FIELDS: tuple[str, ...] = (
    "pension",
    "pension2",
    "ei",
    "qpip",
    "pension_employer",
    "pension2_employer",
    "ei_employer",
    "qpip_employer",
)
TAX_FIELDS: tuple[str, ...] = ("per_period", "additional", "bonus_tax")
ROUNDED = "payroll.calc.rounded"
FLOORED = "payroll.calc.negative_floored"


def money_out(value: Decimal) -> Decimal:
    """A deducted amount: 0 when negative, else rounded half up to the cent."""
    return cents(value) if value > 0 else ZERO


def is_money(value: Decimal) -> bool:
    """Non-negative and already exact to the cent."""
    return value >= 0 and value == value.quantize(Decimal("0.01"))


def _fixed(dto: Any, fields: tuple[str, ...], group: str, result: CalcResult) -> Any:
    changes: dict[str, Decimal] = {}
    for name in fields:
        value: Decimal = getattr(dto, name)
        fixed = money_out(value)
        if fixed != value or (fixed and fixed.as_tuple().exponent != -2):
            changes[name] = fixed
            if result.trace is not None and fixed != value:
                result.trace.add(
                    "inputs",
                    f"{group}.{name}",
                    fixed,
                    "ADR-0016 rounding policy — per-pay amounts to the cent, never negative",
                    working=format(value, "f"),
                    note=FLOORED if value < 0 else ROUNDED,
                )
    return dataclasses.replace(dto, **changes) if changes else dto


def finalize(result: CalcResult) -> CalcResult:
    """``result`` with every per-pay amount to the cent and none negative (module docstring)."""
    return dataclasses.replace(
        result,
        contributions=_fixed(result.contributions, CONTRIBUTION_FIELDS, "contributions", result),
        federal=_fixed(result.federal, TAX_FIELDS, "federal", result),
        provincial=_fixed(result.provincial, TAX_FIELDS, "provincial", result),
    )
