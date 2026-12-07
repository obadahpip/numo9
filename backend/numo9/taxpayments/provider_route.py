"""The provider route (G-09-T15) — sending an initiated payment through the organisation's
provider (P-06), through ``numo9.taxproviders.interface`` only.

``send(payment, user=None)`` — the payment must be **initiated** (approved when it needed
approval). The organisation's route is resolved (``resolve_route``): the provider route or the
bank-file route; assisted only is refused (``taxpayments.provider.assisted`` — the person pays on
the agency's site and records it). The request carries the obligation (kind, agency, program
account, period, due date, balance in cents), the amount in cents, the payment date (today by
default), the source account's public id (never its number) and the payment's **idempotency
key** — the same on every retry, so the provider returns the same payment. The call is logged
and tracked by the gateway (poller, webhooks).

The provider's answer moves the payment (``apply_provider_status``): *submitted* → submitted with
the provider reference; *initiated* (a bank file ready to download) → stays initiated with the
reference and the file; *needs review* → needs review; *failed* / *cancelled* → failed /
cancelled with the reason; *confirmed* → ``status_updates.confirm`` (G-09-T16 / T17).

Errors are mapped to sentences a person can act on (§3.5), the payment left as it was so it can
be sent again with the same key:

- timeout → ``taxpayments.provider.timeout`` ("We didn't hear back from the payment provider.
  Nothing is lost: we'll check the payment's status — don't pay it again elsewhere yet.");
- outage / not configured → ``taxpayments.provider.unavailable`` ("The payment provider isn't
  responding. Nothing was charged. Try again in a few minutes or pay on the CRA or Revenu Québec
  site and record it here.");
- refused (bad account, amount…) → the payment **fails** with the provider's reason.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from numo9.taxproviders.interface import (
    ObligationRef,
    PaymentRequest,
    ProviderError,
    ProviderRefused,
    ProviderTimeout,
    initiate_tracked,
    resolve_route,
    to_cents,
)
from numo9.tenancy.context import org_context

from .models import EventSource, PaymentRoute, PaymentStatus, TaxPayment, TaxPaymentError
from .states import transition

#: The provider's normalised status → the payment's (confirmed is G-09-T16's).
PROVIDER_TO_PAYMENT: dict[str, str] = {
    "submitted": PaymentStatus.SUBMITTED,
    "needs_review": PaymentStatus.NEEDS_REVIEW,
    "failed": PaymentStatus.FAILED,
    "cancelled": PaymentStatus.CANCELLED,
}


def obligation_ref(payment: TaxPayment) -> ObligationRef:
    obligation = payment.obligation
    return ObligationRef(
        organisation_id=str(payment.organisation.public_id),
        obligation_id=str(obligation.public_id),
        kind=obligation.kind,
        agency=obligation.agency,
        program_account=obligation.program_account,
        period_start=obligation.period_start,
        period_end=obligation.period_end,
        due_date=obligation.due_date,
        amount_cents=max(to_cents(obligation.balance), 0),
    )


def payment_request(payment: TaxPayment) -> PaymentRequest:
    from numo9.contacts.models import organisation_today

    return PaymentRequest(
        obligation=obligation_ref(payment),
        amount_cents=to_cents(payment.amount),
        payment_date=payment.payment_date or organisation_today(payment.organisation),
        source_account=str(payment.source_account.public_id) if payment.source_account else "",
        payer_name=payment.organisation.name,
        memo=payment.obligation.label,
    )


def apply_provider_status(
    payment: TaxPayment,
    status: str,
    *,
    ref: str = "",
    raw: str = "",
    confirmation_no: str = "",
    reason: str = "",
    source: str = EventSource.PROVIDER,
    artifact: dict[str, str] | None = None,
) -> TaxPayment:
    """Move the payment to what the provider reports (module docstring)."""
    fields: dict[str, Any] = {}
    if ref and not payment.provider_ref:
        fields["provider_ref"] = ref
    data = {"provider_ref": ref or payment.provider_ref, "raw_status": raw}
    if artifact:
        details = dict(payment.details or {})
        details["artifact"] = artifact
        fields["details"] = details
    if status == "confirmed":  # confirmed at once (G-09-T16 applies the confirmation)
        from .status_updates import confirm

        if fields:
            with org_context(payment.organisation):
                for name, value in fields.items():
                    setattr(payment, name, value)
                payment.save(update_fields=[*fields, "updated_at"])
        return confirm(payment, confirmation_no or ref or payment.provider_ref, source=source)
    target = PROVIDER_TO_PAYMENT.get(status)
    if target is None:  # initiated (bank file ready) or a status handled elsewhere
        if fields:
            with org_context(payment.organisation):
                for name, value in fields.items():
                    setattr(payment, name, value)
                payment.save(update_fields=[*fields, "updated_at"])
        return payment
    if target == PaymentStatus.FAILED:
        fields["failure_reason"] = (reason or _("The provider refused the payment."))[:300]
    return transition(payment, target, source=source, data=data, **fields)


def send(payment: TaxPayment, user: Any = None) -> TaxPayment:
    """Send an initiated payment through the provider (module docstring)."""
    organisation = payment.organisation
    if payment.status != PaymentStatus.INITIATED:
        raise TaxPaymentError.on(
            "status",
            _("Only an initiated payment can be sent."),
            "taxpayments.provider.status",
        )
    try:
        route = resolve_route(organisation)
    except ProviderError as error:
        raise TaxPaymentError.on(
            "route",
            _(
                "The payment provider isn't available. Nothing was charged. Pay on the CRA or "
                "Revenu Québec site and record it here."
            ),
            "taxpayments.provider.unavailable",
        ) from error
    if route.provider is None:
        raise TaxPaymentError.on(
            "route",
            _("This organisation pays on the CRA or Revenu Québec site: record the payment here."),
            "taxpayments.provider.assisted",
        )
    with org_context(organisation):
        payment.route = (
            PaymentRoute.BANK_FILE if route.provider_key == "bank_file" else PaymentRoute.PROVIDER
        )
        payment.provider_key = route.provider_key
        payment.save(update_fields=["route", "provider_key", "updated_at"])
    try:
        answer = initiate_tracked(
            organisation, route.provider, payment_request(payment), payment.idempotency_key
        )
    except ProviderTimeout as error:
        raise TaxPaymentError.on(
            "provider",
            _(
                "We didn't hear back from the payment provider. Nothing is lost: we'll check the "
                "payment's status — don't pay it again elsewhere yet."
            ),
            "taxpayments.provider.timeout",
        ) from error
    except ProviderRefused as error:
        return apply_provider_status(
            payment, "failed", reason=str(error), source=EventSource.PROVIDER
        )
    except ProviderError as error:
        raise TaxPaymentError.on(
            "provider",
            _(
                "The payment provider isn't responding. Nothing was charged. Try again in a few "
                "minutes or pay on the CRA or Revenu Québec site and record it here."
            ),
            "taxpayments.provider.unavailable",
        ) from error
    return apply_provider_status(
        payment,
        str(answer.status),
        ref=answer.ref,
        raw=answer.raw_status,
        confirmation_no=answer.confirmation_no,
        reason=answer.message,
        artifact=answer.artifact or None,
    )
