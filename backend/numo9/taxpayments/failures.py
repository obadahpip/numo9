"""Failure handling (G-09-T23) — a failed payment leaves the tax owing, says so and offers the
assisted route.

``on_failed(payment)`` (a ``states.AFTER_FAILED`` hook — whatever failed it: the provider's
refusal at send, the poller, a webhook, the bank's rejection of a file):

- the obligation stays **owing**: nothing was posted (payments post on confirmation), its
  ``amount_paid`` is untouched — it is rebuilt to be sure (balance, status) and appears again in
  the Owing tab; a new payment may start (failed payments are not in flight; the next attempt
  gets a new idempotency key);
- the payment records the next step: ``details["next_step"]`` = the assisted route and its deep
  link (``assisted.assisted_payload``) — the screen's "pay on the CRA or Revenu Québec site and
  record it here";
- the people are notified (``tax.payment_failed``, mandatory): the reason, the amount still
  owing and the due date, with the same suggestion.
"""

from __future__ import annotations

from typing import Any

from numo9.tenancy.context import org_context

from . import notices
from .models import TaxObligation, TaxPayment


def on_failed(payment: TaxPayment) -> None:
    from .assisted import assisted_payload

    with org_context(payment.organisation):
        obligation = TaxObligation.objects.get(pk=payment.obligation_id)
        obligation.save()  # balance / status recomputed from the (unchanged) amounts
        details: dict[str, Any] = dict(payment.details or {})
        details["next_step"] = {"route": "assisted", **assisted_payload(obligation)}
        TaxPayment.objects.filter(pk=payment.pk).update(details=details)
        payment.details = details
    notices.send(notices.FAILED_EVENT, obligation, reason=payment.failure_reason)
