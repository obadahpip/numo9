"""Posting an early-payment discount (E-07-T04/T05): the journal lines a discount adds to the
payment that takes it.

``discount_lines(document, discount, side, contact)`` — for a bill (``side="purchase"``): **credit
Purchase discounts received**; for an invoice (``side="sales"``): **debit Sales discounts given**
(E-07-T03 accounts, added to an older chart on first use). Either way the payment then settles
``amount + discount`` of the document on AR / AP.

**Tax adjustment** (configurable on the payment term, ``discount_tax_adjust``; off by default):
an early-payment discount is a price reduction, and under the Excise Tax Act the GST/HST (and
QST) charged can be reduced in proportion — the supplier issues a credit note and the buyer's
input tax credit falls by the same tax. With the option on, the discount is split in the
proportion of each tax account to the document total, read from the document's own journal:

- bills: the claimable ITC / ITR (debits on *GST/HST receivable* and *QST receivable*) — those
  parts credit the ITC accounts instead of Purchase discounts received;
- invoices: the tax charged (credits on *GST/HST payable*, *QST payable*, *PST payable*) — those
  parts debit the tax accounts instead of Sales discounts given.

Each tax part is rounded to the cent and the discount account takes the rest, so the lines add up
to the discount exactly. The tax treatment of discounts is the client's to confirm with their
accountant; the default posts the whole discount to the discount account.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.ledger.models import SystemRole
from numo9.ledger.validation import LineSpec

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
PURCHASE = "purchase"
SALES = "sales"
#: side → the tax roles whose share of the document a discount reduces (and which column of the
#: document's journal holds them).
TAX_ROLES: dict[str, tuple[tuple[str, ...], str]] = {
    PURCHASE: ((SystemRole.ITC_RECEIVABLE, SystemRole.QST_ITR), "debit"),
    SALES: ((SystemRole.GST_HST_PAYABLE, SystemRole.QST_PAYABLE, SystemRole.PST_PAYABLE), "credit"),
}


def adjusts_tax(document: Any) -> bool:
    return bool(getattr(getattr(document, "terms", None), "discount_tax_adjust", False))


def tax_shares(document: Any, side: str) -> list[tuple[Any, Decimal]]:
    """``[(tax account, its share of the document total)]`` from the document's journal."""
    entry = getattr(document, "journal_entry", None)
    total = Decimal(getattr(document, "total", 0) or 0)
    if entry is None or total <= 0:
        return []
    roles, column = TAX_ROLES[side]
    sums: dict[int, tuple[Any, Decimal]] = {}
    for line in entry.lines.select_related("account").filter(account__system_role__in=roles):
        value = Decimal(getattr(line, column))
        account, before = sums.get(line.account_id, (line.account, ZERO))
        sums[line.account_id] = (account, before + value)
    return [(account, value / total) for account, value in sums.values() if value > 0]


def discount_lines(document: Any, discount: Decimal, side: str, contact: Any) -> list[LineSpec]:
    """The discount's journal lines (module docstring)."""
    from numo9.ledger.template import discount_account

    discount = Decimal(discount).quantize(CENT)
    if discount <= 0:
        return []
    parts: list[tuple[Any, Decimal]] = []
    if adjusts_tax(document):
        for account, share in tax_shares(document, side):
            part = (discount * share).quantize(CENT, rounding=ROUND_HALF_UP)
            if part > 0:
                parts.append((account, part))
    rest = discount - sum((p for _a, p in parts), ZERO)
    label = _("Early-payment discount")
    lines = []
    for account, amount in [(discount_account(document.organisation, side), rest), *parts]:
        if amount <= 0:
            continue
        if side == PURCHASE:
            lines.append(LineSpec(account, credit=amount, contact=contact, description=label))
        else:
            lines.append(LineSpec(account, debit=amount, contact=contact, description=label))
    return lines
