"""Group term life, board and lodging and allowance handlers (N-03-T10): formula handlers of
the pay-item calculation (``numo9.payroll.items.FORMULAS``), each working out the per-pay
amount from the pay item's ``inputs`` (a pay item without inputs uses its stored amount):

- **group term life insurance** (``group_term_life``) — the premiums the employer paid for the
  employee's coverage in the period + the provincial sales tax on them (an amount, or a rate
  the organisation enters — Numo9 carries no tax rate here) − the premiums the employee paid;
  never below zero. T4 box 14 + code 40, RL-1 boxes A + L (non-cash, pensionable, not
  EI-insurable);
- **board and lodging** (``housing``) — the fair market value of the lodging and meals provided
  in the period − the rent and board the employee paid; never below zero. T4 box 14 + code 30,
  RL-1 boxes A + V (EI-insurable only when cash pay is paid in the period);
- **allowance** (``allowance``) — a cash allowance: kilometres × the organisation's rate per
  kilometre when kilometres are given, else the amount per pay. T4 box 14 + code 40, RL-1 boxes
  A + L (cash: insurable).

Where an item lands on the slips is its type's reporting: ``numo9.payroll.box_codes.
reporting_of(type)`` (a code's "included in" box comes with it).
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from .items import ItemValues, money

ZERO = Decimal("0")


def _number(data: dict[str, Any], key: str) -> Decimal | None:
    raw = data.get(key)
    if raw in (None, ""):
        return None
    try:
        value = Decimal(str(raw).replace(",", "").strip())
    except InvalidOperation:
        value = Decimal("-1")
    if not value.is_finite() or value < 0:
        raise ValidationError(
            {
                key: [
                    ValidationError(
                        _("Enter a valid value (a number of zero or more)."),
                        code="payroll.benefit.input",
                    )
                ]
            }
        )
    return value


def _stored(context: Any) -> ItemValues | None:
    row = context.assignment
    if row is not None and row.amount is not None:
        return ItemValues(amount=money(Decimal(row.amount)))
    return None


def group_term_life(context: Any) -> ItemValues | None:
    row = context.assignment
    data = dict(row.inputs or {}) if row is not None else {}
    premium = _number(data, "premium")
    if premium is None:
        return _stored(context)
    tax = _number(data, "sales_tax")
    rate = _number(data, "sales_tax_rate")
    if tax is None:
        tax = money(premium * rate / Decimal("100")) if rate is not None else ZERO
    paid = _number(data, "employee_paid") or ZERO
    amount = max(ZERO, money(premium + tax - paid))
    return ItemValues(
        amount=amount,
        detail={"premium": f"{premium}", "sales_tax": f"{tax}", "employee_paid": f"{paid}"},
    )


def housing(context: Any) -> ItemValues | None:
    row = context.assignment
    data = dict(row.inputs or {}) if row is not None else {}
    value = _number(data, "fair_market_value")
    if value is None:
        return _stored(context)
    rent = _number(data, "rent_paid") or ZERO
    return ItemValues(
        amount=max(ZERO, money(value - rent)),
        detail={"fair_market_value": f"{value}", "rent_paid": f"{rent}"},
    )


def allowance(context: Any) -> ItemValues | None:
    row = context.assignment
    data = dict(row.inputs or {}) if row is not None else {}
    km = _number(data, "km")
    rate = _number(data, "rate_per_km")
    if km is None or rate is None:
        return _stored(context)
    return ItemValues(
        amount=money(km * rate),
        quantity=km,
        rate=rate,
        detail={"km": f"{km}", "rate_per_km": f"{rate}"},
    )


HANDLERS = {
    "group_term_life": group_term_life,
    "housing": housing,
    "allowance": allowance,
}
