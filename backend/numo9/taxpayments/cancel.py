"""Cancelling a tax payment (G-09-T22).

``cancel(payment, user, reason="")`` (``tax.payments.initiate``):

- **scheduled / awaiting approval** — cancelled at once: nothing was sent;
- **initiated / needs review / submitted** with a provider reference — the provider is asked
  (``numo9.taxproviders.interface.cancel_payment``): when it cancels, the payment is cancelled
  (the change comes back through the status listener); when it refuses — most providers can't
  recall a submitted payment, a downloaded bank file may already be at the bank — the payment is
  left as it is and the refusal says why (``taxpayments.cancel.refused``);
- initiated without a provider reference (not sent yet) — cancelled at once;
- **confirmed / failed / cancelled** — refused (``taxpayments.cancel.final``): money moved, or
  nothing is left to cancel.

A cancellation **reverses nothing** — nothing is posted before confirmation (G-09-T17).
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from numo9.taxproviders.interface import ProviderError, cancel_payment
from numo9.tenancy.context import org_context

from .approvals import _require
from .models import EventSource, PaymentStatus, TaxPayment, TaxPaymentError
from .permissions import PAYMENTS_INITIATE
from .states import transition

AT_ONCE = {PaymentStatus.SCHEDULED, PaymentStatus.AWAITING_APPROVAL}


def cancel(payment: TaxPayment, user: Any, reason: str = "") -> TaxPayment:
    organisation = payment.organisation
    _require(
        user,
        organisation,
        PAYMENTS_INITIATE.key,
        "taxpayments.payment.permission",
        _("You can't pay taxes in this organisation."),
    )
    with org_context(organisation):
        payment.refresh_from_db()
    note = " ".join((reason or "").split())[:300] or str(_("Cancelled"))
    if payment.is_final:
        raise TaxPaymentError.on(
            "status",
            _("This payment is %(status)s: it can't be cancelled.")
            % {"status": str(PaymentStatus(payment.status).label).lower()},
            "taxpayments.cancel.final",
        )
    if payment.status in AT_ONCE or not payment.provider_ref:
        return transition(
            payment, PaymentStatus.CANCELLED, source=EventSource.PERSON, actor=user, note=note
        )
    try:
        result = cancel_payment(organisation, payment.provider_key, payment.provider_ref)
    except ProviderError as error:
        raise TaxPaymentError.on(
            "provider",
            _("The payment provider couldn't be reached to cancel it. Try again later."),
            "taxpayments.cancel.unavailable",
        ) from error
    if not result.cancelled:
        raise TaxPaymentError.on(
            "status",
            _("The provider can't cancel this payment: %(reason)s")
            % {"reason": result.reason or _("it was already sent")},
            "taxpayments.cancel.refused",
        )
    with org_context(organisation):
        payment.refresh_from_db()
    if payment.status != PaymentStatus.CANCELLED:  # the listener didn't get it (untracked)
        payment = transition(
            payment, PaymentStatus.CANCELLED, source=EventSource.PERSON, actor=user, note=note
        )
    return payment
