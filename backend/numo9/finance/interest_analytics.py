"""Interest charged and received in a period (FN-04-T12, wireframe FN-04.4 interest tabs): the
"Interest charged" and "Interest received" tabs of the Credit terms & interest screen.

- ``interest_charged(organisation, date_from, date_to)`` — the late interest charged to customers:
  the charges (``LateFeeCharge``, shared with D-07) whose interest invoice is posted (not void) and
  dated in the period, per customer: count of interest invoices, count of overdue invoices
  charged, amount (base currency at the interest invoice's rate). GL tie-out: the movement of the
  interest income account(s) in the period (credits − debits; the mapped account or the chart's
  default, ``credit_accounts``) — ``difference`` = charged − GL. A D-07 fee posted to another
  account, or a manual journal to the interest income account, shows as a difference.
- ``interest_received(organisation, date_from, date_to)`` — the interest suppliers charged us
  (``SupplierInterest``: from statements or accrued) whose interest bill is posted (not void) and
  dated in the period, per supplier: count, amount, of which not-deductible penalties. GL tie-out:
  the movement of the interest expense and penalty accounts (debits − credits).

Nothing here posts. ``as_dict()`` is the API shape.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db.models import Sum

from numo9.tenancy.context import org_context

from .credit_accounts import INTEREST_EXPENSE, INTEREST_INCOME, PENALTY, account_for

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
CHARGED = "charged"
RECEIVED = "received"


def _cents(value: Any) -> Decimal:
    return Decimal(value or 0).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class InterestGroup:
    key: str  # contact public id
    label: str
    documents: int = 0  # interest invoices / interest bills
    items: int = 0  # overdue invoices charged / supplier interest records
    amount: Decimal = ZERO
    non_deductible: Decimal = ZERO
    _docs: set[int] = field(default_factory=set, repr=False)

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "documents": self.documents,
            "items": self.items,
            "amount": f"{self.amount:.2f}",
            "non_deductible": f"{self.non_deductible:.2f}",
        }


@dataclass
class InterestAnalytics:
    kind: str
    date_from: dt.date
    date_to: dt.date
    groups: list[InterestGroup]
    gl: Decimal
    accounts: list[dict[str, str]]

    @property
    def total(self) -> Decimal:
        return sum((g.amount for g in self.groups), ZERO)

    @property
    def difference(self) -> Decimal:
        return self.total - self.gl

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "date_from": self.date_from.isoformat(),
            "date_to": self.date_to.isoformat(),
            "groups": [g.as_dict() for g in self.groups],
            "total": f"{self.total:.2f}",
            "documents": sum(g.documents for g in self.groups),
            "items": sum(g.items for g in self.groups),
            "non_deductible": f"{sum((g.non_deductible for g in self.groups), ZERO):.2f}",
            "tieout": {
                "accounts": self.accounts,
                "gl": f"{self.gl:.2f}",
                "difference": f"{self.difference:.2f}",
            },
        }


def _gl(organisation: Any, accounts: list[Any], start: dt.date, end: dt.date, sign: int) -> Decimal:
    from numo9.ledger.models import LOCKED_STATUSES, JournalLine

    if not accounts:
        return ZERO
    sums = JournalLine._base_manager.filter(
        organisation=organisation,
        entry__status__in=sorted(LOCKED_STATUSES),
        entry__date__gte=start,
        entry__date__lte=end,
        account_id__in=[a.pk for a in accounts],
    ).aggregate(d=Sum("debit"), c=Sum("credit"))
    return sign * (_cents(sums["d"]) - _cents(sums["c"]))


def _refs(accounts: list[Any]) -> list[dict[str, str]]:
    return [{"id": str(a.public_id), "code": a.code, "name": str(a.name)} for a in accounts]


def _sorted(groups: dict[str, InterestGroup]) -> list[InterestGroup]:
    return sorted(groups.values(), key=lambda g: (-g.amount, g.label.lower()))


def interest_charged(organisation: Any, date_from: dt.date, date_to: dt.date) -> InterestAnalytics:
    """Late interest charged to customers in the period (module docstring)."""
    from numo9.sales.models import POSTED_STATUSES, InvoiceStatus, LateFeeCharge

    groups: dict[str, InterestGroup] = {}
    with org_context(organisation):
        rows = (
            LateFeeCharge.objects.filter(
                fee_invoice__isnull=False,
                fee_invoice__date__gte=date_from,
                fee_invoice__date__lte=date_to,
                fee_invoice__status__in=sorted(POSTED_STATUSES - {InvoiceStatus.VOID}),
            )
            .values_list(
                "fee_invoice_id",
                "fee_invoice__contact__public_id",
                "fee_invoice__contact__display_name",
                "fee_invoice__exchange_rate",
                "amount",
            )
            .order_by("pk")
        )
        for doc, contact, name, rate, amount in rows:
            group = groups.setdefault(str(contact), InterestGroup(str(contact), str(name)))
            group.items += 1
            group.amount += _cents(Decimal(amount) * Decimal(rate or 1))
            if doc not in group._docs:
                group._docs.add(doc)
                group.documents += 1
        income = account_for(organisation, INTEREST_INCOME)
        accounts = [income] if income is not None else []
        gl = _gl(organisation, accounts, date_from, date_to, -1)
    return InterestAnalytics(CHARGED, date_from, date_to, _sorted(groups), gl, _refs(accounts))


def interest_received(organisation: Any, date_from: dt.date, date_to: dt.date) -> InterestAnalytics:
    """Interest suppliers charged in the period (module docstring)."""
    from numo9.purchases.models import BillStatus

    from .models import SupplierInterest

    groups: dict[str, InterestGroup] = {}
    with org_context(organisation):
        rows = (
            SupplierInterest.objects.filter(
                bill__date__gte=date_from,
                bill__date__lte=date_to,
                bill__journal_entry__isnull=False,
            )
            .exclude(bill__status=BillStatus.VOID)
            .values_list(
                "bill_id",
                "contact__public_id",
                "contact__display_name",
                "bill__exchange_rate",
                "amount",
                "non_deductible",
            )
            .order_by("pk")
        )
        for doc, contact, name, rate, amount, penalty in rows:
            group = groups.setdefault(str(contact), InterestGroup(str(contact), str(name)))
            base = _cents(Decimal(amount) * Decimal(rate or 1))
            group.items += 1
            group.amount += base
            if penalty:
                group.non_deductible += base
            if doc not in group._docs:
                group._docs.add(doc)
                group.documents += 1
        accounts: list[Any] = []
        for role in (INTEREST_EXPENSE, PENALTY):
            account = account_for(organisation, role)
            if account is not None and account not in accounts:
                accounts.append(account)
        gl = _gl(organisation, accounts, date_from, date_to, 1)
    return InterestAnalytics(RECEIVED, date_from, date_to, _sorted(groups), gl, _refs(accounts))
