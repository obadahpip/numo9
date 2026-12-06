"""Starting a tax payment (G-09-T12 …) — idempotent, one in flight per obligation.

``idempotency_key(obligation, amount, attempt_no)`` = ``<organisation>:<obligation>:<amount in
cents>:<attempt>`` (the plan's formula; public ids): the attempt counts the obligation's earlier
payments, so a retry after a failure gets a new key while a double submit of the same payment
gets the same one. The key travels to the provider unchanged on every retry (P-06).

``start_payment(obligation, *, amount=None, user=None, route=..., source_account=None,
payment_date=None)`` → ``Started(payment, created)``, in one transaction holding a row lock on
the obligation:

1. an **in-flight payment** of the obligation (scheduled, awaiting approval, initiated,
   submitted, needs review) is returned with ``created = False`` — the second click shows the
   payment already started (§3.5 "This payment is already in progress…");
2. refused (``taxpayments.payment.nothing_owing`` / ``.amount``) when nothing is owing or the
   amount is ≤ 0 or more than the balance (the balance by default; part payments allowed);
3. the payment is created **initiated** with its key, attempt, route, provider, source account
   and payment date, and its first event (``"" → initiated``, by the person).

Two requests racing past step 1 meet the database: the partial unique index (one in flight per
obligation) or the unique key refuses the second insert, which then returns the first payment
(``created = False``) — never two payments.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import IntegrityError, transaction
from django.utils.translation import gettext as _

from numo9.documents.formatting import format_money
from numo9.tenancy.context import org_context

from .history import log_event
from .models import (
    IN_FLIGHT,
    ZERO,
    EventSource,
    PaymentRoute,
    PaymentStatus,
    TaxObligation,
    TaxPayment,
    TaxPaymentError,
)

CENT = Decimal("0.01")


@dataclass(frozen=True)
class Started:
    payment: TaxPayment
    created: bool


def idempotency_key(obligation: TaxObligation, amount: Decimal, attempt_no: int) -> str:
    cents = int((Decimal(amount) * 100).to_integral_value())
    return f"{obligation.organisation.public_id}:{obligation.public_id}:{cents}:{attempt_no}"


def in_flight(obligation: TaxObligation) -> TaxPayment | None:
    found: TaxPayment | None = (
        TaxPayment.objects.filter(
            obligation=obligation, status__in=IN_FLIGHT, deleted_at__isnull=True
        )
        .order_by("created_at")
        .first()
    )
    return found


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def start_payment(
    obligation: TaxObligation,
    *,
    amount: Decimal | None = None,
    user: Any = None,
    route: str = PaymentRoute.PROVIDER,
    provider_key: str = "",
    source_account: Any = None,
    payment_date: dt.date | None = None,
    status: str = PaymentStatus.INITIATED,
) -> Started:
    """Start (or find) the payment of ``obligation`` (module docstring)."""
    with org_context(obligation.organisation):
        try:
            with transaction.atomic():
                return _start(
                    obligation,
                    amount,
                    user,
                    route,
                    provider_key,
                    source_account,
                    payment_date,
                    status,
                )
        except IntegrityError:  # a concurrent request won the race: show its payment
            existing = in_flight(obligation)
            if existing is None:
                raise
            return Started(existing, False)


def _start(
    obligation: TaxObligation,
    amount: Decimal | None,
    user: Any,
    route: str,
    provider_key: str,
    source_account: Any,
    payment_date: dt.date | None,
    status: str,
) -> Started:
    current: TaxObligation = TaxObligation.objects.select_for_update().get(pk=obligation.pk)
    existing = in_flight(current)
    if existing is not None:
        return Started(existing, False)
    balance = Decimal(current.balance)
    if balance <= ZERO:
        raise TaxPaymentError.on(
            "amount",
            _("Nothing is owing on %(obligation)s.") % {"obligation": current.label},
            "taxpayments.payment.nothing_owing",
        )
    value = balance if amount is None else Decimal(amount).quantize(CENT)
    if value <= ZERO or value > balance:
        raise TaxPaymentError.on(
            "amount",
            _("Pay more than 0.00 and at most the balance of %(balance)s.")
            % {"balance": format_money(balance)},
            "taxpayments.payment.amount",
        )
    attempt = TaxPayment.objects.filter(obligation=current).count() + 1
    key = idempotency_key(current, value, attempt)
    same = TaxPayment.objects.filter(idempotency_key=key).first()
    if same is not None:
        return Started(same, False)
    payment = TaxPayment(
        organisation=current.organisation,
        obligation=current,
        amount=value,
        route=route,
        provider_key=provider_key,
        status=status,
        idempotency_key=key,
        attempt_no=attempt,
        source_account=source_account,
        payment_date=payment_date,
        initiated_by=_person(user),
    )
    payment.save()
    log_event(
        payment,
        "",
        status,
        source=EventSource.PERSON if _person(user) else EventSource.SYSTEM,
        actor=user,
        data={"amount": f"{value:.2f}", "route": route, "key": key},
    )
    return Started(payment, True)
