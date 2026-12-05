"""The steps of the corporate tax computation as pure functions (G-08-T05 … T10).

Every function takes plain values (``Decimal`` amounts, dates, tuples) and returns plain values,
so the steps are tested without a database and the same figures are stored in a version's
``steps`` JSON. Amounts are rounded half-up to the cent at each step's result (``to_money``).

1–3 ``income_steps`` (G-08-T05) — accounting net income (accounting book, without the
    computation's own provision journals), the Schedule 1 additions and deductions by category
    (K-07-T12, plus a CCA claim not posted yet) and **net income for tax** = accounting NI +
    additions − deductions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

ZERO = Decimal("0.00")


def cents(value: Decimal) -> str:
    return f"{Decimal(value):.2f}"


@dataclass(frozen=True)
class Adjustment:
    """One Schedule 1 line: a category's effect on net income for tax (``amount`` positive)."""

    key: str
    label: str
    schedule1_line: str
    kind: str  # "addition" | "deduction"
    amount: Decimal
    source: str = "schedule1"  # "schedule1" (K-07 ledger) | "cca_pending" (I-03, not posted)
    journals: tuple[dict[str, Any], ...] = field(default=())

    @property
    def signed(self) -> Decimal:
        return self.amount if self.kind == "addition" else -self.amount

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "schedule1_line": self.schedule1_line,
            "kind": self.kind,
            "amount": cents(self.amount),
            "source": self.source,
            "journals": list(self.journals),
        }


@dataclass(frozen=True)
class IncomeSteps:
    accounting_net_income: Decimal
    additions: tuple[Adjustment, ...]
    deductions: tuple[Adjustment, ...]

    @property
    def total_additions(self) -> Decimal:
        return sum((a.amount for a in self.additions), ZERO)

    @property
    def total_deductions(self) -> Decimal:
        return sum((a.amount for a in self.deductions), ZERO)

    @property
    def net_income_for_tax(self) -> Decimal:
        return self.accounting_net_income + self.total_additions - self.total_deductions

    def as_dict(self) -> dict[str, Any]:
        return {
            "accounting_net_income": cents(self.accounting_net_income),
            "additions": [a.as_dict() for a in self.additions],
            "deductions": [a.as_dict() for a in self.deductions],
            "total_additions": cents(self.total_additions),
            "total_deductions": cents(self.total_deductions),
            "net_income_for_tax": cents(self.net_income_for_tax),
        }


def income_steps(accounting_net_income: Decimal, adjustments: list[Adjustment]) -> IncomeSteps:
    """Steps 1–3: split the adjustments into additions and deductions (zero lines dropped)."""
    kept = [a for a in adjustments if a.amount != ZERO]
    return IncomeSteps(
        Decimal(accounting_net_income),
        tuple(a for a in kept if a.kind == "addition"),
        tuple(a for a in kept if a.kind == "deduction"),
    )


__all__ = ["ZERO", "Adjustment", "IncomeSteps", "cents", "income_steps"]
