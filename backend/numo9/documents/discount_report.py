"""Early-payment discounts captured and missed (E-07-T07) — the query behind the report (E-07-T08)
and the purchases overview's missed-discount card (E-07-T11); it feeds the cost of forgoing
discounts in Phase 2 (FN-04).

``discount_report(organisation, side, date_from, date_to, today=None)`` → ``DiscountReport``:

- **captured** — the discounts taken by payments dated in the period: bill payments posted
  (``side="purchase"``) / payment allocations still in place (``side="sales"``), one row per
  document with what was taken;
- **missed** — documents whose discount window **ended in the period and has passed** (``until``
  < ``today``), posted and not void, for the discount their terms offered less what payments
  took: paid late, part-paid, or still unpaid. A window still open isn't missed yet.

Rows carry the document (id, number, contact, date, window end), the full discount, what was
taken and what was missed; ``captured`` / ``missed`` are the totals, so the overview card's figure
is the report's.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db.models import Sum
from django.utils import timezone

from .early_discount import document_terms

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
PURCHASE = "purchase"
SALES = "sales"
SIDES = (PURCHASE, SALES)


@dataclass(frozen=True)
class DiscountRow:
    document_id: str
    number: str
    contact: str
    date: dt.date
    until: dt.date | None
    offered: Decimal
    taken: Decimal
    missed: Decimal

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.document_id,
            "number": self.number,
            "contact": self.contact,
            "date": self.date.isoformat(),
            "until": self.until.isoformat() if self.until else None,
            "offered": f"{self.offered:.2f}",
            "taken": f"{self.taken:.2f}",
            "missed": f"{self.missed:.2f}",
        }


@dataclass
class DiscountReport:
    side: str
    date_from: dt.date
    date_to: dt.date
    captured_rows: list[DiscountRow] = field(default_factory=list)
    missed_rows: list[DiscountRow] = field(default_factory=list)

    @property
    def captured(self) -> Decimal:
        return sum((r.taken for r in self.captured_rows), ZERO)

    @property
    def missed(self) -> Decimal:
        return sum((r.missed for r in self.missed_rows), ZERO)

    def as_dict(self) -> dict[str, Any]:
        return {
            "side": self.side,
            "date_from": self.date_from.isoformat(),
            "date_to": self.date_to.isoformat(),
            "captured": f"{self.captured:.2f}",
            "missed": f"{self.missed:.2f}",
            "captured_rows": [r.as_dict() for r in self.captured_rows],
            "missed_rows": [r.as_dict() for r in self.missed_rows],
        }


def _money(value: Any) -> Decimal:
    return Decimal(value or 0).quantize(CENT)


def _sources(side: str) -> tuple[Any, Any, str, dict[str, Any]]:
    """(document model, payment model, its document link, the filter of the payments that
    count)."""
    if side == PURCHASE:
        from numo9.purchases.models import Bill, BillPayment, BillPaymentStatus

        return Bill, BillPayment, "bill", {"status": BillPaymentStatus.POSTED}
    from numo9.sales.models import Invoice, PaymentAllocation

    return Invoice, PaymentAllocation, "invoice", {"reversed_at__isnull": True}


def _documents(side: str, model: Any) -> Any:
    posted: tuple[str, ...]
    if side == PURCHASE:
        from numo9.purchases.models import BillStatus

        posted = (BillStatus.AWAITING_PAYMENT, BillStatus.PARTIALLY_PAID, BillStatus.PAID)
    else:
        from numo9.sales.models import InvoiceStatus

        posted = (
            InvoiceStatus.APPROVED,
            InvoiceStatus.SENT,
            InvoiceStatus.PARTIALLY_PAID,
            InvoiceStatus.PAID,
        )
    return model.objects.filter(status__in=posted, deleted_at__isnull=True).select_related(
        "contact", "terms"
    )


def _row(document: Any, offered: Decimal, taken: Decimal, until: dt.date | None) -> DiscountRow:
    return DiscountRow(
        document_id=str(document.public_id),
        number=document.number or getattr(document, "supplier_invoice_no", ""),
        contact=document.contact.display_name,
        date=document.date,
        until=until,
        offered=offered,
        taken=taken,
        missed=max(offered - taken, ZERO),
    )


def discount_report(
    organisation: Any,
    side: str,
    date_from: dt.date,
    date_to: dt.date,
    *,
    today: dt.date | None = None,
) -> DiscountReport:
    """Discounts captured and missed in the period (module docstring)."""
    from numo9.tenancy.context import org_context

    if side not in SIDES:
        raise ValueError(side)
    today = today or timezone.localdate()
    report = DiscountReport(side, date_from, date_to)
    document_model, payment_model, link, counted = _sources(side)
    with org_context(organisation):
        taken_in_period: dict[int, Decimal] = defaultdict(lambda: ZERO)
        rows = payment_model._base_manager.filter(
            organisation=organisation,
            discount__gt=0,
            date__gte=date_from,
            date__lte=date_to,
            **counted,
        )
        for doc_id, total in rows.values_list(f"{link}_id").annotate(total=Sum("discount")):
            taken_in_period[doc_id] = _money(total)
        taken_ever: dict[int, Decimal] = {
            doc_id: _money(total)
            for doc_id, total in payment_model._base_manager.filter(
                organisation=organisation, discount__gt=0, **counted
            )
            .values_list(f"{link}_id")
            .annotate(total=Sum("discount"))
        }
        documents = _documents(side, document_model)
        for document in documents.filter(pk__in=list(taken_in_period)).order_by("date", "pk"):
            terms = document_terms(document)
            offered = terms.full_discount if terms else taken_in_period[document.pk]
            report.captured_rows.append(
                _row(
                    document, offered, taken_in_period[document.pk], terms.until if terms else None
                )
            )
        window_candidates = documents.filter(
            terms__discount_pct__gt=0,
            terms__discount_days__gt=0,
            date__lte=date_to,
            date__gte=date_from - dt.timedelta(days=366),
        ).order_by("date", "pk")
        for document in window_candidates:
            terms = document_terms(document)
            if terms is None or terms.until is None:
                continue
            if not (date_from <= terms.until <= date_to) or terms.until >= today:
                continue
            offered = terms.full_discount
            taken = taken_ever.get(document.pk, ZERO)
            if offered - taken > ZERO:
                report.missed_rows.append(_row(document, offered, taken, terms.until))
    return report
