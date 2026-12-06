"""The provider gateway (P-06-T13 / T14) — every call G-09 makes to a provider goes through here.

- ``quote(organisation, provider, obligation)`` / ``initiate(organisation, provider, request,
  key)`` / ``status(organisation, provider_key, ref)`` / ``cancel(organisation, provider_key,
  ref)`` — run the adapter call **in the organisation's context**, log it (``calls.call``,
  P-06-T05) and keep the payment's ``TrackedPayment`` up to date: an initiate creates it (the
  same key again returns the same one — the adapter is idempotent, the log shows the replay)
  and schedules the first status check in 5 minutes unless the payment is already final;
- ``apply_status(tracked, result, source)`` — the one place a status change is applied, whether
  it comes from the poller, the webhook endpoint or a person's action on the bank-file route:
  saves the status, raw status, confirmation, failure reason, the next poll time
  (``next_poll_after``) and ``final_at``, and calls every listener in ``STATUS_LISTENERS`` with
  a ``StatusChange`` when the normalised status (or the confirmation) changed. G-09 registers its
  listener there (G-09-T16) — this app never imports G-09.

``next_poll_after(submitted_at, now)``: 5 minutes while the payment is less than 24 hours old,
then 1 hour; None once final (P-06-T13).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from django.db import transaction
from django.utils import timezone

from numo9.tenancy.context import org_context

from . import calls
from .interface import (
    CancelResult,
    ObligationRef,
    PaymentRequest,
    ProviderPayment,
    ProviderStatus,
    Quote,
    TaxPaymentProvider,
    get_provider,
    is_final,
)

FAST = dt.timedelta(minutes=5)
SLOW = dt.timedelta(hours=1)
FAST_FOR = dt.timedelta(hours=24)


@dataclass(frozen=True)
class StatusChange:
    organisation_id: int
    provider_key: str
    ref: str
    idempotency_key: str
    previous: str
    status: str
    raw_status: str
    confirmation_no: str
    failure_reason: str
    source: str  # "initiate" | "poll" | "webhook" | "action"


#: Called with every ``StatusChange`` (G-09 registers here).
STATUS_LISTENERS: list[Callable[[StatusChange], None]] = []


def next_poll_after(submitted_at: dt.datetime, now: dt.datetime, status: str) -> dt.datetime | None:
    if is_final(status):
        return None
    return now + (FAST if now - submitted_at < FAST_FOR else SLOW)


def quote(organisation: Any, provider: TaxPaymentProvider, obligation: ObligationRef) -> Quote:
    with org_context(organisation):
        return calls.call(
            provider,
            "quote",
            lambda: provider.quote(obligation),
            organisation=organisation,
            request=obligation,
        )


def initiate(
    organisation: Any, provider: TaxPaymentProvider, request: PaymentRequest, key: str
) -> tuple[ProviderPayment, Any]:
    """Initiate (idempotent per key) and track; (the provider's answer, the TrackedPayment)."""
    from .models import TrackedPayment

    with org_context(organisation):
        payment = calls.call(
            provider,
            "initiate",
            lambda: provider.initiate(request, key),
            organisation=organisation,
            idempotency_key=key,
            request=request,
        )
        now = timezone.now()
        with transaction.atomic():
            tracked = (
                TrackedPayment.objects.select_for_update()
                .filter(provider_key=provider.key, ref=payment.ref)
                .first()
            )
            if tracked is None:
                tracked = TrackedPayment(
                    organisation=organisation,
                    provider_key=provider.key,
                    ref=payment.ref,
                    idempotency_key=key,
                    obligation_ref=request.obligation.obligation_id[:120],
                    amount_cents=payment.amount_cents,
                    status=payment.status,
                    raw_status=payment.raw_status[:40],
                    confirmation_no=payment.confirmation_no[:40],
                    failure_reason=payment.message[:200],
                    submitted_at=now,
                    next_poll_at=next_poll_after(now, now, payment.status),
                    final_at=now if is_final(payment.status) else None,
                )
                tracked.save()
        return payment, tracked


def _apply(
    tracked: Any, result: ProviderStatus, source: str, now: dt.datetime
) -> StatusChange | None:
    previous, previous_confirmation = tracked.status, tracked.confirmation_no
    tracked.status = str(result.status)
    tracked.raw_status = result.raw_status[:40]
    tracked.confirmation_no = (result.confirmation_no or tracked.confirmation_no)[:40]
    tracked.failure_reason = (result.failure_reason or "")[:200]
    tracked.next_poll_at = next_poll_after(tracked.submitted_at, now, tracked.status)
    if is_final(tracked.status) and tracked.final_at is None:
        tracked.final_at = now
    tracked.save()
    if previous == tracked.status and previous_confirmation == tracked.confirmation_no:
        return None
    return StatusChange(
        tracked.organisation_id,
        tracked.provider_key,
        tracked.ref,
        tracked.idempotency_key,
        previous,
        tracked.status,
        tracked.raw_status,
        tracked.confirmation_no,
        tracked.failure_reason,
        source,
    )


def apply_status(tracked: Any, result: ProviderStatus, source: str) -> StatusChange | None:
    """Apply a provider status to the tracked payment, tell listeners (module docstring)."""
    from .models import TrackedPayment

    with org_context(tracked.organisation), transaction.atomic():
        current = TrackedPayment.objects.select_for_update().get(pk=tracked.pk)
        if is_final(current.status):  # a final status never changes (replays, late polls)
            return None
        change = _apply(current, result, source, timezone.now())
    if change is not None:
        with org_context(tracked.organisation):
            for listener in list(STATUS_LISTENERS):
                listener(change)
    return change


def tracked_payment(organisation: Any, provider_key: str, ref: str) -> Any:
    from .models import TrackedPayment

    with org_context(organisation):
        return TrackedPayment.objects.filter(provider_key=provider_key, ref=ref).first()


def status(organisation: Any, provider_key: str, ref: str, *, source: str = "poll") -> Any:
    """Ask the provider, log, apply; the TrackedPayment (refreshed)."""
    provider = get_provider(provider_key)
    with org_context(organisation):
        result = calls.call(
            provider,
            "status",
            lambda: provider.status(ref),
            organisation=organisation,
            ref=ref,
        )
        tracked = tracked_payment(organisation, provider_key, ref)
        if tracked is None:
            return None
        tracked.polls += 1
        tracked.last_polled_at = timezone.now()
        tracked.save(update_fields=["polls", "last_polled_at", "updated_at"])
    apply_status(tracked, result, source)
    return tracked_payment(organisation, provider_key, ref)


def cancel(organisation: Any, provider_key: str, ref: str) -> CancelResult:
    provider = get_provider(provider_key)
    with org_context(organisation):
        result = calls.call(
            provider, "cancel", lambda: provider.cancel(ref), organisation=organisation, ref=ref
        )
        tracked = tracked_payment(organisation, provider_key, ref)
    if tracked is not None and result.cancelled:
        apply_status(
            tracked, ProviderStatus(ref, result.status, "cancelled", "", result.reason), "action"
        )
    return result
