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
    converted = convert_each(lines, currency=currency, rate=rate)
    return reconcile(converted, rounding_account, total=total, description=description)


def convert_each(lines: Sequence[LineSpec], *, currency: str, rate: Decimal) -> list[LineSpec]:
    """Each line converted on its own, keeping its foreign amount — no balancing (the caller
    adds its own lines, then ``reconcile``)."""
    rate = Decimal(rate)
    return [
        replace(
            foreign_line(line, to_base(_signed(line), rate), _signed(line), currency, rate),
            tax_parts=convert_parts(line.tax_parts, rate),
        )
        for line in lines
    ]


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


# ---- the rate of a document (R-02-T03) ---------------------------------------------------------


def document_is_foreign(document: Any) -> bool:
    from .rates import base_currency

    return is_foreign(document.currency or "", base_currency(document.organisation))


def document_rate(document: Any) -> Decimal:
    """The rate a document converts at: 1 in the base currency; its own rate when one was set
    (typed or resolved, anything but the default 1); else the rate of its date (R-01 resolver,
    ``RateMissing`` when none is known)."""
    if not document_is_foreign(document):
        return ONE
    stored = Decimal(document.exchange_rate or ONE)
    if stored != ONE:
        return stored
    from .rates import resolve_rate

    return resolve_rate(document.organisation, document.currency, document.date).rate


def fix_rate(document: Any) -> Decimal:
    """Store the document's rate before it posts (``document_rate``; nothing saved here: the
    caller saves the document with its other posted figures)."""
    document.exchange_rate = document_rate(document)
    return Decimal(document.exchange_rate)


def preview_rate(document: Any) -> Decimal:
    """``document_rate`` for a preview of a draft: the stored rate when no rate is known yet."""
    from .rates import RateMissing

    try:
        return document_rate(document)
    except RateMissing:
        return Decimal(document.exchange_rate or ONE)


def fix_rate_or_refuse(document: Any, refuse: Any) -> Decimal:
    """``fix_rate`` in an approval: no rate known for the document date is a refusal of the
    caller's kind (``refuse(message, code)``) naming the missing rate."""
    from .rates import RateMissing

    try:
        return fix_rate(document)
    except RateMissing as error:
        raise refuse(" ".join(error.messages), "currencies.rate.missing") from None


def set_document_rate(document: Any, requested: Any = None, *, changed: bool = True) -> None:
    """The editors' rule for a document's rate on save (R-02-T03): a rate typed on the document
    wins; a base-currency document is 1; a foreign one takes the rate of its date when its
    currency or date changed or it has none yet (kept at 1 when no rate is known: approving it
    then asks for one); otherwise its rate stays."""
    from .rates import RateMissing

    if not document_is_foreign(document):
        document.exchange_rate = ONE
        return
    if requested not in (None, ""):
        document.exchange_rate = Decimal(requested)
        return
    if changed or Decimal(document.exchange_rate or ONE) == ONE:
        document.exchange_rate = ONE
        try:
            document.exchange_rate = document_rate(document)
        except RateMissing:
            document.exchange_rate = ONE


def settlement_lines(
    *,
    control: Account,
    contact: Any,
    money: Account,
    currency: str,
    value: Decimal,
    carried_rate: Decimal,
    money_rate: Decimal,
    money_out: bool,
    organisation: Any,
    description: str = "",
) -> list[LineSpec]:
    """R-02 — a foreign credit refunded (money out: a customer credit or credit note paid back;
    money in: a supplier paying a credit back): the AR / AP side at the CAD the credit carried,
    the bank at the rate of the refund, the difference realised on the FX gain or loss account.
    Every line but the FX one keeps the document amount."""
    carried = to_base(value, carried_rate)
    paid = to_base(value, money_rate)
    sign = 1 if money_out else -1
    lines = [
        foreign_line(
            LineSpec(control, contact=contact, description=description),
            sign * carried,
            sign * value,
            currency,
            carried_rate,
        ),
        foreign_line(
            LineSpec(money, description=description),
            -sign * paid,
            -sign * value,
            currency,
            money_rate,
        ),
    ]
    gain = sign * (carried - paid)  # paid back less CAD than it carried / received more
    if gain:
        lines.append(
            LineSpec(
                fx_account(organisation),
                **_side(-gain),
                description=_("Realised exchange gain or loss"),
            )
        )
    return lines


def refund_rate(
    organisation: Any, currency: str, bank_account: Any, date: Any, refuse: Any
) -> Decimal:
    """The rate of a foreign refund: the bank account must hold the credit's currency; the
    rate of the date (R-01); ``refuse(message, code)`` otherwise."""
    from .rates import RateMissing, resolve_rate

    held = (getattr(bank_account, "currency", "") or "").upper()
    if held != currency.upper():
        raise refuse(
            _("A %(currency)s credit is refunded from a %(currency)s bank account.")
            % {"currency": currency.upper()},
            "currencies.refund.currency",
        )
    try:
        return resolve_rate(organisation, currency, date).rate
    except RateMissing as error:
        raise refuse(" ".join(error.messages), "currencies.rate.missing") from None
