"""Instalments and credits paid toward a tax year (G-08-T09).

Manual entry until tax payments (G-09, Phase 4) feed them: ``payments_of(organisation, tax_year)``
(the live rows as step 7's ``Payment`` values), ``add_payment(...)`` (amount > 0, refused
otherwise with ``tax.corporate.payment_amount``) and ``remove_payment(...)`` (soft delete; only
manual entries — a G-09 row is changed in tax payments, ``tax.corporate.payment_source``). Every
change is audited and marks the year's computation out of date (G-08-T11)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import CorptaxError, InstalmentPayment, PaymentSource
from .steps import Payment


def payments_of(organisation: Any, tax_year: int) -> tuple[Payment, ...]:
    with org_context(organisation):
        rows = InstalmentPayment.objects.filter(tax_year=tax_year, deleted_at__isnull=True)
        return tuple(
            Payment(row.paid_on, Decimal(row.amount), row.reference, row.source) for row in rows
        )


def payment_rows(organisation: Any, tax_year: int) -> list[InstalmentPayment]:
    with org_context(organisation):
        return list(InstalmentPayment.objects.filter(tax_year=tax_year, deleted_at__isnull=True))


def changed(organisation: Any, tax_year: int, reason: str) -> None:
    """Tell the year's computation its inputs changed (G-08-T11 hooks in here)."""
    from . import versions

    versions.mark_stale(organisation, tax_year, reason)


def add_payment(
    organisation: Any,
    tax_year: int,
    *,
    paid_on: dt.date,
    amount: Decimal,
    reference: str = "",
    user: Any = None,
) -> InstalmentPayment:
    if Decimal(amount) <= 0:
        raise CorptaxError.on(
            "amount", _("Enter an amount greater than 0."), "tax.corporate.payment_amount"
        )
    with org_context(organisation):
        row = InstalmentPayment(
            organisation=organisation,
            tax_year=tax_year,
            paid_on=paid_on,
            amount=Decimal(amount),
            reference=reference,
            source=PaymentSource.MANUAL,
        )
        if getattr(user, "is_authenticated", False):
            row.created_by = user
        row.save()
    changed(organisation, tax_year, "payments")
    return row


def remove_payment(organisation: Any, public_id: Any) -> InstalmentPayment:
    with org_context(organisation):
        row: InstalmentPayment = InstalmentPayment.objects.get(
            public_id=public_id, deleted_at__isnull=True
        )
        if row.source != PaymentSource.MANUAL:
            raise CorptaxError.on(
                "source",
                _("This payment comes from tax payments: change it there."),
                "tax.corporate.payment_source",
            )
        row.soft_delete()
    changed(organisation, row.tax_year, "payments")
    return row


__all__ = ["add_payment", "payment_rows", "payments_of", "remove_payment"]
