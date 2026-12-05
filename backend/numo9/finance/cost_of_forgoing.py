"""Cost of forgoing a bill's early-payment discount (FN-04-T05, EXTRA X9, wireframe FN-04.2) —
the figures of the bill's "pay now or later" banner.

``for_bill(bill, today=…, pay_on=…)`` → ``CostOfForgoing``:

- **state** — ``open`` (an approved, unpaid bill whose term has a discount and whose window is
  still open today: the banner offers the two choices), ``captured`` (a posted payment took the
  discount — E-07 posted it, FN-04 only reports it: amount and payment date), ``missed`` (the
  window has closed and the discount offered was not taken in full), ``none`` (no banner: the term
  has no discount, the bill is a draft, void or paid without a discount, or the window ends before
  the bill date);
- **the two choices** (``open``): pay by the discount date — the open balance less the discount
  still offered (``documents.early_discount.discount_fields``, the same figures as the E-07 bill
  fields) and the saving; or pay on the due date — the full open balance and the days of credit
  gained (due date − discount date);
- **annual cost** — the effective annual cost of paying on the due date instead, from the Formula
  Registry: ``finance.cost_of_forgoing_discount`` resolved for the organisation on the bill date
  (the client's approved version wins over the Numo9 default, FN-04-T04), evaluated on
  d = the term's discount % ÷ 100, N = the bill's net days (due date − bill date), D = its discount
  days (window end − bill date) — the bill's own dates, so an end-of-month term uses the days it
  really gives. ``annual_cost`` is the formula's value (a fraction a year), ``annual_cost_pct``
  the value × 100 rounded half up to 2 decimals (2/10 net 30 → 37.24); with the formula version
  used (``formulas.services.version_ref``) so the figure can be traced. No figure (``None``) when
  N ≤ D (the window reaches the due date: waiting gains no credit) or no approved formula applies;
- **pay_on** (optional) — what a payment of the open balance on that date costs: the discount it
  would earn (E-07's rule: inside the window, never before the bill date) and the amount to pay.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from numo9.formulas.services import FormulaNotFound, evaluate_version, require, version_ref

from .formula_defaults import COST_OF_FORGOING_KEY

ZERO = Decimal("0.00")
HUNDRED = Decimal("100")
OPEN = "open"
CAPTURED = "captured"
MISSED = "missed"
NONE = "none"


@dataclass(frozen=True)
class AnnualCost:
    value: Decimal  # the formula's result: a fraction a year
    inputs: dict[str, str]
    formula: dict[str, Any]  # version_ref of the version used
    expression: str

    @property
    def pct(self) -> Decimal:
        return (self.value * HUNDRED).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class CostOfForgoing:
    state: str
    currency: str
    discount_pct: Decimal
    discount_days: int
    net_days: int | None
    bill_date: dt.date
    discount_until: dt.date | None
    due_date: dt.date | None
    amount_due: Decimal
    discount: Decimal  # still offered (open), taken (captured) or missed (missed)
    pay_now: Decimal | None  # the open balance less the discount still offered (open)
    extra_days: int | None  # days of credit gained by paying on the due date
    days_left: int | None
    captured_on: dt.date | None
    annual_cost: AnnualCost | None
    pay_on: dt.date | None = None
    pay_on_discount: Decimal | None = None
    pay_on_amount: Decimal | None = None

    def as_dict(self) -> dict[str, Any]:
        def day(value: dt.date | None) -> str | None:
            return value.isoformat() if value else None

        def money(value: Decimal | None) -> str | None:
            return f"{value:.2f}" if value is not None else None

        cost = self.annual_cost
        return {
            "state": self.state,
            "currency": self.currency,
            "discount_pct": f"{self.discount_pct.normalize():f}",
            "discount_days": self.discount_days,
            "net_days": self.net_days,
            "bill_date": day(self.bill_date),
            "discount_until": day(self.discount_until),
            "due_date": day(self.due_date),
            "amount_due": money(self.amount_due),
            "discount": money(self.discount),
            "pay_now": money(self.pay_now),
            "pay_later": money(self.amount_due) if self.state == OPEN else None,
            "extra_days": self.extra_days,
            "days_left": self.days_left,
            "captured_on": day(self.captured_on),
            "annual_cost": str(cost.value) if cost else None,
            "annual_cost_pct": f"{cost.pct:.2f}" if cost else None,
            "formula": (
                {**cost.formula, "expression": cost.expression, "inputs": cost.inputs}
                if cost
                else None
            ),
            "pay_on": day(self.pay_on),
            "pay_on_discount": money(self.pay_on_discount),
            "pay_on_amount": money(self.pay_on_amount),
        }


def annual_cost(
    pct: Decimal, net_days: int, discount_days: int, *, organisation: Any = None, on: dt.date
) -> AnnualCost | None:
    """The registry's cost of forgoing a ``pct`` % discount for ``net_days`` − ``discount_days``
    more days of credit (module docstring); ``None`` without a figure."""
    if pct <= 0 or net_days <= discount_days:
        return None
    try:
        formula = require(COST_OF_FORGOING_KEY, organisation=organisation, on=on)
    except FormulaNotFound:
        return None
    result = evaluate_version(formula, {"d": pct / HUNDRED, "N": net_days, "D": discount_days})
    return AnnualCost(result.value, result.inputs, version_ref(formula), formula.expression)


def _captured(bill: Any) -> tuple[Decimal, dt.date | None]:
    from numo9.purchases.models import BillPayment, BillPaymentStatus

    rows = list(
        BillPayment._base_manager.filter(
            bill_id=bill.pk, status=BillPaymentStatus.POSTED, discount__gt=0
        )
        .order_by("date", "pk")
        .values_list("date", "discount")
    )
    taken = sum((Decimal(d) for _, d in rows), ZERO)
    return taken, (rows[-1][0] if rows else None)


def for_bill(
    bill: Any, *, today: dt.date | None = None, pay_on: dt.date | None = None
) -> CostOfForgoing:
    """The banner's figures for ``bill`` (module docstring)."""
    from django.utils import timezone

    from numo9.documents.early_discount import document_terms, for_payment
    from numo9.orgsettings.locks import local_date
    from numo9.purchases.bill_payments import OPEN_BILL
    from numo9.purchases.models import BillStatus

    organisation = bill.organisation
    today = today or local_date(organisation, timezone.now())
    term = getattr(bill, "terms", None)
    terms = document_terms(bill)
    pct = Decimal(str(getattr(term, "discount_pct", 0) or 0))
    days = int(getattr(term, "discount_days", 0) or 0)
    is_open = bill.status in OPEN_BILL
    owed = Decimal(bill.amount_due) if is_open else ZERO
    net_days = (bill.due_date - bill.date).days if bill.due_date else None
    until = terms.until if terms else None
    taken, taken_on = _captured(bill)

    def build(state: str, **values: Any) -> CostOfForgoing:
        base: dict[str, Any] = {
            "state": state,
            "currency": bill.currency,
            "discount_pct": pct,
            "discount_days": days,
            "net_days": net_days,
            "bill_date": bill.date,
            "discount_until": until,
            "due_date": bill.due_date,
            "amount_due": owed,
            "discount": ZERO,
            "pay_now": None,
            "extra_days": None,
            "days_left": None,
            "captured_on": None,
            "annual_cost": None,
        }
        base.update(values)
        return CostOfForgoing(**base)

    unposted = (BillStatus.DRAFT, BillStatus.AWAITING_APPROVAL, BillStatus.VOID)
    if (
        terms is None
        or until is None
        or until < bill.date
        or terms.full_discount <= 0
        or bill.status in unposted
    ):
        return build(NONE)
    window = (until - bill.date).days
    cost = (
        annual_cost(pct, net_days, window, organisation=organisation, on=bill.date)
        if net_days is not None
        else None
    )
    extra = (bill.due_date - until).days if bill.due_date else None
    if taken > 0:
        return build(CAPTURED, discount=taken, captured_on=taken_on, annual_cost=cost)
    left = min(max(terms.full_discount - taken, ZERO), owed)
    if is_open and terms.available_on(today, bill.date) and left > 0:
        values: dict[str, Any] = {}
        if pay_on is not None:
            paid = for_payment(
                terms,
                owed - left if terms.available_on(pay_on, bill.date) else owed,
                pay_on,
                open_balance=owed,
                already_discounted=taken,
                document_date=bill.date,
            )
            values = {
                "pay_on": pay_on,
                "pay_on_discount": paid.discount,
                "pay_on_amount": owed - paid.discount,
            }
        return build(
            OPEN,
            discount=left,
            pay_now=owed - left,
            extra_days=extra,
            days_left=terms.days_left(today),
            annual_cost=cost,
            **values,
        )
    if today > until:
        return build(MISSED, discount=terms.full_discount - taken, annual_cost=cost)
    return build(NONE)
