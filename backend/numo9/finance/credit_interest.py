"""Customer overdue interest (FN-04-T06): how much late interest an overdue invoice has earned,
as at a date, under the late-interest terms of its payment term (B-01 + FN-04-T02).

**The rule** (wireframe FN-04.3, the D-07 rule extended):

- the **basis** is the overdue balance *day by day*: the current revision's total (D-03b) less the
  payments, customer credits and early-payment discounts allocated (D-05, E-07) and the credit
  notes applied, each from its own date — a partial payment lowers the balance from the day it is
  dated; an allocation removed by the as-at date never counted;
- nothing is charged until the **grace period** (days after the due date) has passed; then
  interest runs **from the due date** — or from the end of the invoice's last charge
  (``LateFeeCharge``, shared with D-07, so the same days are never charged twice) — to the as-at
  date, and **stops at payment**: days with a zero balance earn nothing;
- **day count actual/365**; a rate per month is 12 × the monthly rate a year; **simple** interest =
  Σ balance × annual rate × days / 365; **compound** interest grows the balance plus the interest
  accrued, compounding monthly (a monthly rate) or yearly (a yearly rate), for fractions of a
  period too: ``(balance + accrued) × ((1 + r) ^ (days × periods a year / 365)) − balance``;
- the amount is rounded half up to the cent; an amount above zero but below the term's
  **minimum** charge is raised to it;
- in the **invoice's currency** (balances are document amounts);
- **skipped**, with the reason, never charged: an invoice in dispute (D-07-T07), a customer who
  opted out of reminders (D-07, ``reminders_opt_out``), an interest or fee invoice (no interest
  on interest), an invoice without a due date, a term without late interest (and no active D-07
  late-fee policy to fall back on), or still within its grace period.

The rate comes from the invoice's payment term (``Invoice.terms``); a term without a rate falls
back to the organisation's active D-07 ``LateFeePolicy`` (its rate % a year, simple, its grace
days and minimum fee), the same fallback D-07 uses.

``calculate(terms, total, movements, due_date, as_at, charged_until)`` is the pure calculation;
``overdue_interest(organisation, as_at, contact=…, include_skipped=…)`` reads the books and returns
one ``OverdueInterest`` per open invoice (the interest run, FN-04-T07, and its preview use it).
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import Any

from numo9.tenancy.context import org_context

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
DAYS_IN_YEAR = Decimal("365")
MONTH = "month"
YEAR = "year"
SIMPLE = "simple"
COMPOUND = "compound"

# Why an invoice is not charged (shown in the run preview).
SKIP_DISPUTED = "disputed"
SKIP_OPTED_OUT = "opted_out"
SKIP_INTEREST_INVOICE = "interest_invoice"
SKIP_NO_DUE_DATE = "no_due_date"
SKIP_NO_RATE = "no_rate"
SKIP_GRACE = "within_grace"
SKIP_CHARGED = "charged"


@dataclass(frozen=True)
class InterestTerms:
    """Late-interest terms as the calculator reads them."""

    rate_pct: Decimal
    period: str = YEAR
    method: str = SIMPLE
    grace_days: int = 0
    minimum: Decimal = ZERO

    @property
    def annual_pct(self) -> Decimal:
        return self.rate_pct * 12 if self.period == MONTH else self.rate_pct

    @property
    def periods_a_year(self) -> Decimal:
        return Decimal(12) if self.period == MONTH else Decimal(1)

    @classmethod
    def of_term(cls, term: Any) -> InterestTerms | None:
        rate = Decimal(getattr(term, "late_interest_pct", 0) or 0) if term is not None else ZERO
        if rate <= ZERO:
            return None
        return cls(
            rate_pct=rate,
            period=str(getattr(term, "late_interest_period", YEAR) or YEAR),
            method=str(getattr(term, "late_interest_method", SIMPLE) or SIMPLE),
            grace_days=int(getattr(term, "late_interest_grace_days", 0) or 0),
            minimum=Decimal(getattr(term, "late_interest_minimum", 0) or 0),
        )

    @classmethod
    def of_policy(cls, policy: Any) -> InterestTerms | None:
        if policy is None or not policy.is_active or Decimal(policy.rate_pct) <= ZERO:
            return None
        return cls(
            rate_pct=Decimal(policy.rate_pct),
            grace_days=int(policy.grace_days),
            minimum=Decimal(policy.min_fee),
        )


@dataclass(frozen=True)
class Calculation:
    start: dt.date
    end: dt.date
    days: int  # days in the window with a balance (stops at payment)
    balance: Decimal  # the overdue balance at the end of the window (or when it was paid)
    exact: Decimal  # before rounding and the minimum
    amount: Decimal  # rounded half up, raised to the minimum


def _segments(
    total: Decimal, movements: Iterable[tuple[dt.date, Decimal]], start: dt.date, end: dt.date
) -> list[tuple[Decimal, int]]:
    """``[(balance, days)]`` from ``start`` to ``end``: the balance on a day counts the movements
    (amounts settled) dated on or before it."""
    settled = sorted((day, Decimal(amount)) for day, amount in movements if day <= end)
    balance = Decimal(total) - sum((a for day, a in settled if day <= start), ZERO)
    changes: dict[dt.date, Decimal] = defaultdict(lambda: ZERO)
    for day, amount in settled:
        if day > start:
            changes[day] += amount
    out: list[tuple[Decimal, int]] = []
    cursor = start
    for day in sorted(changes):
        if day > cursor:
            out.append((max(balance, ZERO), (day - cursor).days))
            cursor = day
        balance -= changes[day]
    if end > cursor:
        out.append((max(balance, ZERO), (end - cursor).days))
    return out


def _accrue(terms: InterestTerms, segments: list[tuple[Decimal, int]]) -> Decimal:
    annual = terms.annual_pct / Decimal(100)
    if terms.method != COMPOUND:
        return sum((b * annual * Decimal(n) / DAYS_IN_YEAR for b, n in segments), Decimal(0))
    rate = terms.rate_pct / Decimal(100)
    accrued = Decimal(0)
    with localcontext() as ctx:
        ctx.prec = 34
        for balance, days in segments:
            if balance <= ZERO:
                continue  # paid: interest stops, the accrued interest doesn't grow
            exponent = Decimal(days) * terms.periods_a_year / DAYS_IN_YEAR
            factor = (Decimal(1) + rate) ** exponent
            accrued = (balance + accrued) * factor - balance
    return accrued


def calculate(
    terms: InterestTerms,
    total: Decimal,
    movements: Iterable[tuple[dt.date, Decimal]],
    due_date: dt.date,
    as_at: dt.date,
    charged_until: dt.date | None = None,
) -> Calculation | None:
    """The interest of one invoice as at ``as_at`` (module docstring), or None when nothing is
    due: within the grace period, nothing left to charge since ``charged_until``, or paid."""
    if (as_at - due_date).days <= terms.grace_days:
        return None
    start = max(due_date, charged_until or due_date)
    if as_at <= start:
        return None
    segments = _segments(total, list(movements), start, as_at)
    charged = [(b, n) for b, n in segments if b > ZERO]
    if not charged:
        return None
    days = sum(n for _b, n in charged)
    end = start
    for balance, n in segments:  # the window stops on the day the balance reached zero
        if balance <= ZERO:
            break
        end += dt.timedelta(days=n)
    exact = _accrue(terms, segments)
    amount = Decimal(exact).quantize(CENT, rounding=ROUND_HALF_UP)
    if amount > ZERO and amount < terms.minimum:
        amount = Decimal(terms.minimum).quantize(CENT)
    if amount <= ZERO:
        return None
    return Calculation(start, end, days, charged[-1][0].quantize(CENT), exact, amount)


@dataclass(frozen=True)
class OverdueInterest:
    """One open invoice in the interest run: what it earned, or why it is skipped."""

    invoice_id: int
    public_id: str
    number: str
    contact_id: int
    currency: str
    due_date: dt.date | None
    balance: Decimal  # the overdue balance as at the date
    terms: InterestTerms | None
    calculation: Calculation | None
    skipped: str | None = None

    @property
    def amount(self) -> Decimal:
        return self.calculation.amount if self.calculation else ZERO


def _movements(invoice_ids: list[int], as_at: dt.date) -> dict[int, list[tuple[dt.date, Decimal]]]:
    """What settled each invoice, dated: payment / credit allocations (amount + the discount they
    took) and credit-note applications, live at the end of ``as_at``."""
    from django.db.models import Q

    from numo9.sales.models import CreditApplication, PaymentAllocation

    live = Q(date__lte=as_at) & (Q(reversed_at__isnull=True) | Q(reversed_at__date__gt=as_at))
    out: dict[int, list[tuple[dt.date, Decimal]]] = defaultdict(list)
    for invoice_id, day, amount, discount in PaymentAllocation._base_manager.filter(
        live, invoice_id__in=invoice_ids
    ).values_list("invoice_id", "date", "amount", "discount"):
        out[invoice_id].append((day, Decimal(amount) + Decimal(discount)))
    for invoice_id, day, amount in CreditApplication._base_manager.filter(
        live, invoice_id__in=invoice_ids
    ).values_list("invoice_id", "date", "amount"):
        out[invoice_id].append((day, Decimal(amount)))
    return out


def interest_invoice_ids(organisation: Any) -> set[int]:
    """Invoices that charge interest or late fees (never charged interest themselves)."""
    from numo9.sales.models import LateFeeCharge

    with org_context(organisation):
        return set(
            LateFeeCharge.objects.filter(fee_invoice__isnull=False).values_list(
                "fee_invoice_id", flat=True
            )
        )


def overdue_interest(
    organisation: Any,
    as_at: dt.date,
    *,
    contact: Any = None,
    include_skipped: bool = False,
) -> list[OverdueInterest]:
    """The interest each open invoice has earned as at ``as_at`` (module docstring); with
    ``include_skipped`` also the open overdue invoices that aren't charged, with the reason."""
    from numo9.sales.current import current_invoices
    from numo9.sales.late_fees import policy_of
    from numo9.sales.models import Invoice, LateFeeCharge

    policy_terms = InterestTerms.of_policy(policy_of(organisation))
    with org_context(organisation):
        open_items = current_invoices(organisation, contact=contact, as_at=as_at, open_only=True)
        ids = [item.invoice_id for item in open_items]
        rows = {
            row.pk: row
            for row in Invoice._base_manager.filter(pk__in=ids).select_related("terms", "contact")
        }
        charged: dict[int, dt.date] = {}
        for invoice_id, end in LateFeeCharge.objects.filter(invoice_id__in=ids).values_list(
            "invoice_id", "end"
        ):
            charged[invoice_id] = max(end, charged.get(invoice_id, end))
        fee_invoices = interest_invoice_ids(organisation)
        moves = _movements(ids, as_at)
    lines: list[OverdueInterest] = []
    for item in open_items:
        row = rows[item.invoice_id]
        if item.due_date is not None and item.due_date >= as_at:
            continue  # not overdue: never listed
        terms = InterestTerms.of_term(row.terms) or policy_terms
        reason: str | None = None
        result: Calculation | None = None
        if item.due_date is None:
            reason = SKIP_NO_DUE_DATE
        elif item.invoice_id in fee_invoices:
            reason = SKIP_INTEREST_INVOICE
        elif getattr(row, "disputed", False):
            reason = SKIP_DISPUTED
        elif getattr(row.contact, "reminders_opt_out", False):
            reason = SKIP_OPTED_OUT
        elif terms is None:
            reason = SKIP_NO_RATE
        elif (as_at - item.due_date).days <= terms.grace_days:
            reason = SKIP_GRACE
        else:
            result = calculate(
                terms,
                item.total,
                moves.get(item.invoice_id, []),
                item.due_date,
                as_at,
                charged.get(item.invoice_id),
            )
            if result is None:
                reason = SKIP_CHARGED
        if reason is not None and not include_skipped:
            continue
        lines.append(
            OverdueInterest(
                invoice_id=item.invoice_id,
                public_id=item.public_id,
                number=item.number,
                contact_id=item.contact_id,
                currency=item.currency,
                due_date=item.due_date,
                balance=item.balance,
                terms=terms,
                calculation=result,
                skipped=reason,
            )
        )
    return lines
