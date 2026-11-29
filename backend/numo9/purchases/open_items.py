"""Payables open items (K-03-T04): the bills and supplier credits still open **as at** a date —
the ``payables`` source of the open-item query (``numo9.reports.open_items``, K-03-T01) that the
aged payables reports and the AP control reconciliation (K-03-T05) read.

Amounts are signed like the receivables side: **positive is owed** (a bill we owe the supplier),
**negative is a credit** (a supplier credit not yet used). As at the end of ``as_at``:

- a **bill** counts when it is posted and dated on or before ``as_at`` (a void bill counts only
  while its void journal is dated after ``as_at``; voided on its own date — the default — it never
  does). What is open is ``total − holdback still held − paid − supplier credits applied``, each
  **as at**:

  - *paid* — the bill payments (E-06) posted and dated on or before ``as_at``, cash plus the
    early-payment discount (both settle the bill); one voided after ``as_at`` still counts. Any
    part of ``amount_paid`` no payment row explains (an opening bill's payments before the
    conversion, C-05-T03) counts from the bill's date;
  - *credited* — supplier credit applications dated on or before ``as_at`` (and the part of
    ``amount_credited`` no application explains, from the bill's date);
  - *held* — the holdback less what was released by ``as_at`` (each release posts its own
    journal, Dr Holdbacks payable / Cr AP, on its date, E-02-T06);

- a **supplier credit** counts when approved (or partly / fully applied) and dated on or before
  ``as_at``: ``−(total − applied − refunded)``, applications and refunds as at their dates.

Payments and credits dated after ``as_at`` therefore leave the bill open in the report of
``as_at``, as on the receivables side.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from decimal import Decimal
from typing import Any

from django.db.models import Q, Sum

from numo9.reports.open_items import ZERO, OpenDocument, Side, register_source

CENT = Decimal("0.01")


def _money(value: Any) -> Decimal:
    return Decimal(value or 0).quantize(CENT)


def _sums(rows: Any, key: str, value: Any = "amount") -> dict[int, Decimal]:
    return {
        row[key]: _money(row["total"])
        for row in rows.order_by().values(key).annotate(total=Sum(value))
    }


def _explained(stored: Any, recorded: Decimal) -> Decimal:
    """The part of a stored running total that no dated row explains (counted from the
    document's date): never negative."""
    return max(ZERO, _money(stored) - recorded)


class PayablesOpenItems:
    """Bills and supplier credits (module docstring)."""

    side: Side = "payables"

    def open_documents(
        self, organisation: Any, as_at: dt.date, contacts: set[int] | None
    ) -> list[OpenDocument]:
        from django.db.models import F
        from django.utils.translation import gettext as _

        from numo9.ledger.models import LOCKED_STATUSES, JournalLine, SystemRole

        from .bill_posting import SOURCE_TYPE
        from .models import (
            Bill,
            BillPayment,
            BillPaymentStatus,
            BillStatus,
            SupplierCredit,
            SupplierCreditApplication,
            SupplierCreditRefund,
            SupplierCreditStatus,
        )

        bills = Bill._base_manager.filter(
            organisation=organisation,
            deleted_at__isnull=True,
            date__lte=as_at,
        ).filter(
            Q(
                status__in=(
                    BillStatus.AWAITING_PAYMENT,
                    BillStatus.PARTIALLY_PAID,
                    BillStatus.PAID,
                )
            )
            | Q(status=BillStatus.VOID, void_entry__date__gt=as_at)
        )
        credits = SupplierCredit._base_manager.filter(
            organisation=organisation,
            deleted_at__isnull=True,
            date__lte=as_at,
            status__in=(
                SupplierCreditStatus.APPROVED,
                SupplierCreditStatus.PARTIALLY_APPLIED,
                SupplierCreditStatus.APPLIED,
            ),
        )
        if contacts is not None:
            bills = bills.filter(contact_id__in=contacts)
            credits = credits.filter(contact_id__in=contacts)
        bills_list = list(bills)
        credits_list = list(credits)
        bill_ids = [b.pk for b in bills_list]

        payments = BillPayment._base_manager.filter(organisation=organisation, bill_id__in=bill_ids)
        settled = F("amount") + F("discount")
        paid_now = _sums(payments.filter(status=BillPaymentStatus.POSTED), "bill_id", settled)
        paid_then = _sums(
            payments.filter(date__lte=as_at).filter(
                Q(status=BillPaymentStatus.POSTED)
                | Q(status=BillPaymentStatus.VOID, void_entry__date__gt=as_at)
            ),
            "bill_id",
            settled,
        )
        applications = SupplierCreditApplication._base_manager.filter(organisation=organisation)
        applied_all = _sums(applications.filter(bill_id__in=bill_ids), "bill_id")
        applied_then = _sums(applications.filter(bill_id__in=bill_ids, date__lte=as_at), "bill_id")
        # Holdback releases: the bill's own journals other than its posting, crediting AP.
        releases: dict[str, list[tuple[dt.date, Decimal]]] = defaultdict(list)
        held = [b for b in bills_list if _money(b.holdback_released) > ZERO]
        if held:
            own = {b.journal_entry_id for b in held if b.journal_entry_id}
            lines = (
                JournalLine._base_manager.filter(
                    organisation=organisation,
                    account__system_role=SystemRole.AP,
                    entry__status__in=sorted(LOCKED_STATUSES),
                    entry__source_type=SOURCE_TYPE,
                    entry__source_id__in=[str(b.public_id) for b in held],
                    credit__gt=0,
                )
                .exclude(entry_id__in=own)
                .values_list("entry__source_id", "entry__date", "credit")
            )
            for source_id, day, amount in lines:
                releases[str(source_id)].append((day, _money(amount)))

        out: list[OpenDocument] = []
        for bill in bills_list:
            paid = _explained(bill.amount_paid, paid_now.get(bill.pk, ZERO)) + paid_then.get(
                bill.pk, ZERO
            )
            credited = _explained(
                bill.amount_credited, applied_all.get(bill.pk, ZERO)
            ) + applied_then.get(bill.pk, ZERO)
            rows = releases.get(str(bill.public_id), [])
            released = _explained(bill.holdback_released, sum((a for _d, a in rows), ZERO)) + sum(
                (a for d, a in rows if d <= as_at), ZERO
            )
            still_held = max(ZERO, _money(bill.holdback_amount) - released)
            outstanding = _money(bill.total) - still_held - paid - credited
            if outstanding == ZERO:
                continue
            out.append(
                OpenDocument(
                    side=self.side,
                    kind="bill",
                    contact_id=bill.contact_id,
                    document=bill.number or str(_("Bill")),
                    ref=str(bill.public_id),
                    date=bill.date,
                    due_date=bill.due_date,
                    original=_money(bill.total),
                    outstanding=outstanding,
                    currency=bill.currency,
                )
            )

        credit_ids = [c.pk for c in credits_list]
        used_all = _sums(
            SupplierCreditApplication._base_manager.filter(credit_id__in=credit_ids), "credit_id"
        )
        used_then = _sums(
            SupplierCreditApplication._base_manager.filter(
                credit_id__in=credit_ids, date__lte=as_at
            ),
            "credit_id",
        )
        refunded_all = _sums(
            SupplierCreditRefund._base_manager.filter(credit_id__in=credit_ids), "credit_id"
        )
        refunded_then = _sums(
            SupplierCreditRefund._base_manager.filter(credit_id__in=credit_ids, date__lte=as_at),
            "credit_id",
        )
        for credit in credits_list:
            applied = _explained(credit.amount_applied, used_all.get(credit.pk, ZERO)) + (
                used_then.get(credit.pk, ZERO)
            )
            refunded = _explained(credit.amount_refunded, refunded_all.get(credit.pk, ZERO)) + (
                refunded_then.get(credit.pk, ZERO)
            )
            left = _money(credit.total) - applied - refunded
            if left <= ZERO:
                continue
            out.append(
                OpenDocument(
                    side=self.side,
                    kind="supplier_credit",
                    contact_id=credit.contact_id,
                    document=credit.supplier_reference or str(_("Supplier credit")),
                    ref=str(credit.public_id),
                    date=credit.date,
                    due_date=None,
                    original=-_money(credit.total),
                    outstanding=-left,
                    currency=credit.currency,
                )
            )
        return out


PAYABLES = register_source(PayablesOpenItems())
