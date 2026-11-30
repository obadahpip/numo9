"""Currency conversion of postings (R-02-T02): document amounts → ledger (base currency) amounts.

The ledger keeps every amount in the organisation's base currency (CAD); a foreign-currency
document posts its amounts **converted at the document rate**, each journal line keeping the
document's own amount beside it (``LineSpec.currency`` / ``foreign_amount`` / ``exchange_rate``,
R-02-T01).

**Rounding** — ``to_base(amount, rate)`` is ``amount × rate`` rounded to the cent **half to
even** (banker's rounding: …x.xx5 goes to the even cent, so rounding errors don't drift one way
over many lines). Rates keep 10 decimals (R-01).

**Line-sum reconciliation** — lines converted one by one don't always add up to the converted
total: USD 0.01 + 0.01 + 0.01 at 1.5 is 0.02 + 0.02 + 0.02 = 0.06 CAD, the total USD 0.03 is
0.04 CAD. The converted **total** (the control line: AR on an invoice, AP on a bill, the bank on a
payment) is the figure that must hold, so:

- ``convert_lines(lines, currency=…, rate=…, rounding_account=…, total=i)`` converts each line,
  sets line ``i`` to the converted total of its own foreign amount, and books the cent difference
  on the **rounding account** (the 6900 "Rounding" system account — Xero's 860) on its own line
  without a foreign amount, per book; with ``total=None`` only the imbalance of the converted
  lines is booked there. Invariant (Hypothesis-tested): Σ converted lines + rounding = converted
  total, and the journal balances in CAD.
- ``convert_line_tax(line_tax, rate)`` — a document line's calculated tax converted component by
  component (CRA: GST/HST at the rate of the day the tax is payable — the document date), so the
  posted tax lines (G-05) add up exactly to the tax control lines built from them.

``rounding_account(organisation)`` is the organisation's Rounding account, added from the chart
template when the chart has none.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.ledger.models import Account, Book, SystemRole
from numo9.ledger.validation import LineSpec, TaxPart

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
ONE = Decimal("1")


def to_base(amount: Decimal, rate: Decimal) -> Decimal:
    """``amount × rate`` to the cent, half to even (module docstring)."""
    return (Decimal(amount) * Decimal(rate)).quantize(CENT, rounding=ROUND_HALF_EVEN)


def is_foreign(currency: str, base: str) -> bool:
    return bool(currency) and currency.upper() != base.upper()


def role_account(organisation: Any, role: str) -> Account:
    """The organisation's account for a system ``role`` (Rounding, FX gain or loss…), added
    from the chart template when the chart has none."""
    found = Account._base_manager.filter(
        organisation=organisation, system_role=role, deleted_at__isnull=True
    ).first()
    if found is not None:
        return found
    from numo9.ledger.template import ensure_system_account
    from numo9.orgsettings.service import get_settings

    province = get_settings(organisation).physical_province or "ON"
    return ensure_system_account(organisation, role, province=province)


def rounding_account(organisation: Any) -> Account:
    return role_account(organisation, SystemRole.ROUNDING)


def fx_account(organisation: Any) -> Account:
    """The foreign exchange gain or loss account (4520) — realised and unrealised FX."""
    return role_account(organisation, SystemRole.FX_GAIN_LOSS)


def _signed(line: LineSpec) -> Decimal:
    return Decimal(line.debit or 0) - Decimal(line.credit or 0)


def _side(amount: Decimal) -> dict[str, Any]:
    return {"debit": amount, "credit": ZERO} if amount >= 0 else {"debit": ZERO, "credit": -amount}


def convert_parts(parts: Sequence[TaxPart], rate: Decimal) -> tuple[TaxPart, ...]:
    """A line's tax parts (G-05) in the base currency."""
    return tuple(
        replace(
            part,
            basis=to_base(part.basis, rate),
            tax=to_base(part.tax, rate),
            recoverable=to_base(part.recoverable, rate),
            non_recoverable=to_base(part.tax, rate) - to_base(part.recoverable, rate)
            if part.non_recoverable
            else ZERO,
        )
        for part in parts
    )


def foreign_line(
    line: LineSpec, base_amount: Decimal, foreign: Decimal, currency: str, rate: Decimal | None
) -> LineSpec:
    """``line`` with ``base_amount`` (signed) as its ledger amount and ``foreign`` (signed) as
    its document amount."""
    return replace(
        line,
        **_side(base_amount),
        currency=currency,
        foreign_amount=foreign,
        exchange_rate=rate,
    )


def convert_lines(
    lines: Sequence[LineSpec],
    *,
    currency: str,
    rate: Decimal,
    rounding_account: Account | int,
    total: int | None = None,
    description: str = "",
) -> list[LineSpec]:
    """Convert document-currency lines to the ledger (module docstring)."""
    rate = Decimal(rate)
    converted: list[LineSpec] = []
    for line in lines:
        foreign = _signed(line)
        converted.append(
            replace(
                foreign_line(line, to_base(foreign, rate), foreign, currency, rate),
                tax_parts=convert_parts(line.tax_parts, rate),
            )
        )
    return reconcile(converted, rounding_account, total=total, description=description)


def reconcile(
    lines: Sequence[LineSpec],
    rounding_account: Account | int,
    *,
    total: int | None = None,
    target: Decimal | None = None,
    description: str = "",
) -> list[LineSpec]:
    """Balance converted lines: line ``total`` (when given) takes ``target`` (signed; by default
    its own foreign amount converted at its rate) and every book's remaining cent difference goes
    to ``rounding_account``."""
    result = list(lines)
    if total is not None:
        line = result[total]
        if target is None:
            foreign = Decimal(line.foreign_amount or 0)
            target = to_base(foreign, Decimal(line.exchange_rate or ONE))
        result[total] = replace(line, **_side(target))
    books: dict[str, Decimal] = {}
    for line in result:
        books[line.book] = books.get(line.book, ZERO) + _signed(line)
    for book, imbalance in books.items():
        if imbalance:
            result.append(
                LineSpec(
                    rounding_account,
                    **_side(-imbalance),
                    book=book if book in Book.values else Book.BOTH,
                    description=description or _("Currency conversion rounding"),
                )
            )
    return result


def convert_line_tax(line_tax: Any, rate: Decimal) -> Any:
    """A document line's ``LineTax`` (G-01) in the base currency, component by component: the
    claimable part and the cost add up to the converted tax of each component."""
    from numo9.tax.calculator import ComponentTax, LineTax

    rate = Decimal(rate)
    components = []
    for part in line_tax.components:
        amount = to_base(part.amount, rate)
        claimable = to_base(part.claimable, rate)
        cost = amount - claimable if part.cost else ZERO
        components.append(ComponentTax(part.link, part.rate, amount, claimable, cost))
    return LineTax(line_tax.code, to_base(line_tax.net, rate), tuple(components))
