"""Discount analytics (FN-04-T10, wireframe FN-04.4): early-payment discounts **captured** and
**missed**, amounts and counts, by supplier / customer or by month, with the tie-out to the
discount accounts in the GL.

``discount_analytics(organisation, side, date_from, date_to, group_by=…, today=…)`` →
``DiscountAnalytics``:

- **captured** — the discounts taken by payments dated in the period, as E-07 posted them (E-07
  is the only poster; nothing here posts): bill payments posted (``side="purchase"``, discount
  received) / payment allocations in place (``side="sales"``, discount allowed); grouped by the
  document's contact or by the payment's month; the count is the number of documents;
- **missed** — the E-07 report's missed discounts (``documents.discount_report``): documents whose
  discount window ended in the period and has passed, for the discount offered less what was
  taken; grouped by contact or by the month the window ended;
- amounts in the **base currency** (the payment's rate for captured, the document's for missed);
  ``share`` = captured ÷ (captured + missed) by amount.

**GL tie-out** (data validation): ``gl_discount`` — the movement in the period of the discount
account(s) (E-07's system account and, when one is mapped, the mapped account: credits − debits
for discount received, debits − credits for discount allowed); ``gl_tax_share`` — the part of
the discounts E-07 posted to the GST/HST and QST accounts because the term reduces the tax
(``discount_tax_adjust``), read from the payment journals; ``difference`` = captured − GL
discount − tax share: 0.00 when the books hold exactly the discounts the payments took. Anything
else posted to a discount account (a manual journal) shows as a difference.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db.models import Sum

from numo9.tenancy.context import org_context

from .credit_accounts import DISCOUNT_ALLOWED, DISCOUNT_RECEIVED, mapped_account

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
PURCHASE = "purchase"
SALES = "sales"
BY_CONTACT = "contact"
BY_MONTH = "month"


def _cents(value: Any) -> Decimal:
    return Decimal(value or 0).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class DiscountGroup:
    key: str  # contact public id or "YYYY-MM"
    label: str
    captured_count: int = 0
    captured: Decimal = ZERO
    missed_count: int = 0
    missed: Decimal = ZERO
    _captured_docs: set[int] = field(default_factory=set, repr=False)
    _missed_docs: set[str] = field(default_factory=set, repr=False)

    @property
    def share(self) -> Decimal | None:
        offered = self.captured + self.missed
        return None if offered <= 0 else (self.captured * 100 / offered).quantize(Decimal("0.1"))

    def as_dict(self) -> dict[str, Any]:
        share = self.share
        return {
            "key": self.key,
            "label": self.label,
            "captured_count": self.captured_count,
            "captured": f"{self.captured:.2f}",
            "missed_count": self.missed_count,
            "missed": f"{self.missed:.2f}",
            "share": None if share is None else f"{share:.1f}",
        }


@dataclass
class DiscountAnalytics:
    side: str
    date_from: dt.date
    date_to: dt.date
    group_by: str
    groups: list[DiscountGroup]
    gl_discount: Decimal
    gl_tax_share: Decimal

    @property
    def captured(self) -> Decimal:
        return sum((g.captured for g in self.groups), ZERO)

    @property
    def missed(self) -> Decimal:
        return sum((g.missed for g in self.groups), ZERO)

    @property
    def captured_count(self) -> int:
        return sum(g.captured_count for g in self.groups)

    @property
    def missed_count(self) -> int:
        return sum(g.missed_count for g in self.groups)

    @property
    def difference(self) -> Decimal:
        return self.captured - self.gl_discount - self.gl_tax_share

    def as_dict(self) -> dict[str, Any]:
        offered = self.captured + self.missed
        return {
            "side": self.side,
            "date_from": self.date_from.isoformat(),
            "date_to": self.date_to.isoformat(),
            "group_by": self.group_by,
            "groups": [g.as_dict() for g in self.groups],
            "captured": f"{self.captured:.2f}",
            "captured_count": self.captured_count,
            "missed": f"{self.missed:.2f}",
            "missed_count": self.missed_count,
            "share": None if offered <= 0 else f"{self.captured * 100 / offered:.1f}",
            "tieout": {
                "gl_discount": f"{self.gl_discount:.2f}",
                "gl_tax_share": f"{self.gl_tax_share:.2f}",
                "difference": f"{self.difference:.2f}",
            },
        }


def _captured_rows(organisation: Any, side: str, start: dt.date, end: dt.date) -> list[Any]:
    """(document id, contact public id, contact name, date, discount in base currency, journal
    entry id) per payment that took a discount in the period."""
    rows: Any
    if side == PURCHASE:
        from numo9.purchases.models import BillPayment, BillPaymentStatus

        rows = BillPayment._base_manager.filter(
            organisation=organisation,
            status=BillPaymentStatus.POSTED,
            discount__gt=0,
            date__gte=start,
            date__lte=end,
        ).values_list(
            "bill_id",
            "bill__contact__public_id",
            "bill__contact__display_name",
            "date",
            "discount",
            "exchange_rate",
            "journal_entry_id",
        )
    else:
        from numo9.sales.models import PaymentAllocation

        rows = PaymentAllocation._base_manager.filter(
            organisation=organisation,
            reversed_at__isnull=True,
            discount__gt=0,
            date__gte=start,
            date__lte=end,
        ).values_list(
            "invoice_id",
            "invoice__contact__public_id",
            "invoice__contact__display_name",
            "date",
            "discount",
            "payment__exchange_rate",
            "payment__journal_entry_id",
        )
    return [
        (doc, str(contact), name, day, _cents(Decimal(discount) * Decimal(rate or 1)), entry)
        for doc, contact, name, day, discount, rate, entry in rows
    ]


def _discount_accounts(organisation: Any, side: str) -> list[int]:
    from numo9.ledger.models import Account, SystemRole

    role = SystemRole.PURCHASE_DISCOUNTS if side == PURCHASE else SystemRole.SALES_DISCOUNTS
    ids = set(
        Account._base_manager.filter(organisation=organisation, system_role=role).values_list(
            "pk", flat=True
        )
    )
    mapped = mapped_account(
        organisation, DISCOUNT_RECEIVED if side == PURCHASE else DISCOUNT_ALLOWED
    )
    if mapped is not None:
        ids.add(mapped.pk)
    return sorted(ids)


def _gl(organisation: Any, side: str, start: dt.date, end: dt.date, entries: set[int]) -> Any:
    """(discount account movement, tax share in the discounts' payment journals)."""
    from numo9.documents.discount_posting import TAX_ROLES
    from numo9.ledger.models import LOCKED_STATUSES, JournalLine

    sign = 1 if side == SALES else -1  # allowed: a debit balance; received: a credit balance
    lines = JournalLine._base_manager.filter(
        organisation=organisation,
        entry__status__in=sorted(LOCKED_STATUSES),
        entry__date__gte=start,
        entry__date__lte=end,
    )
    sums = lines.filter(account_id__in=_discount_accounts(organisation, side)).aggregate(
        d=Sum("debit"), c=Sum("credit")
    )
    discount = sign * (_cents(sums["d"]) - _cents(sums["c"]))
    roles, _column = TAX_ROLES[side]
    tax = lines.filter(entry_id__in=entries, account__system_role__in=roles).aggregate(
        d=Sum("debit"), c=Sum("credit")
    )
    tax_share = sign * (_cents(tax["d"]) - _cents(tax["c"]))
    return discount, tax_share


def discount_analytics(
    organisation: Any,
    side: str,
    date_from: dt.date,
    date_to: dt.date,
    *,
    group_by: str = BY_CONTACT,
    today: dt.date | None = None,
) -> DiscountAnalytics:
    """Discounts captured and missed in the period, grouped, with the GL tie-out (module
    docstring)."""
    from numo9.documents.discount_report import discount_report

    if side not in (PURCHASE, SALES):
        raise ValueError(side)
    if group_by not in (BY_CONTACT, BY_MONTH):
        raise ValueError(group_by)
    groups: dict[str, DiscountGroup] = {}

    def group(key: str, label: str) -> DiscountGroup:
        return groups.setdefault(key, DiscountGroup(key, label))

    with org_context(organisation):
        captured = _captured_rows(organisation, side, date_from, date_to)
        for doc, contact, name, day, amount, _entry in captured:
            target = group(contact, name) if group_by == BY_CONTACT else group(f"{day:%Y-%m}", "")
            target.captured += amount
            if doc not in target._captured_docs:
                target._captured_docs.add(doc)
                target.captured_count += 1
        missed = discount_report(organisation, side, date_from, date_to, today=today).missed_rows
        if missed:
            documents = _documents(organisation, side, [row.document_id for row in missed])
            for row in missed:
                contact, rate = documents[row.document_id]
                until = row.until or row.date
                target = (
                    group(contact, row.contact)
                    if group_by == BY_CONTACT
                    else group(f"{until:%Y-%m}", "")
                )
                target.missed += _cents(row.missed * rate)
                if row.document_id not in target._missed_docs:
                    target._missed_docs.add(row.document_id)
                    target.missed_count += 1
        entries = {entry for *_rest, entry in captured if entry is not None}
        gl_discount, gl_tax_share = _gl(organisation, side, date_from, date_to, entries)
    for item in groups.values():
        if group_by == BY_MONTH:
            item.label = item.key
    ordered = sorted(
        groups.values(),
        key=lambda g: g.key if group_by == BY_MONTH else (-(g.captured + g.missed), g.label),
    )
    return DiscountAnalytics(side, date_from, date_to, group_by, ordered, gl_discount, gl_tax_share)


def _documents(organisation: Any, side: str, public_ids: list[str]) -> dict[str, Any]:
    """public id → (contact public id, exchange rate) of the missed documents."""
    if side == PURCHASE:
        from numo9.purchases.models import Bill as Model
    else:
        from numo9.sales.models import Invoice as Model  # type: ignore[assignment]
    rows = Model._base_manager.filter(
        organisation=organisation, public_id__in=public_ids
    ).values_list("public_id", "contact__public_id", "exchange_rate")
    return {str(pid): (str(contact), Decimal(rate or 1)) for pid, contact, rate in rows}
