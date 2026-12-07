"""Connect event handlers of mandates (P-04-T05) — registered with the event processor (stored
once by event id, run once, in the organisation's tenant context):

- ``setup_intent.succeeded`` / ``setup_intent.requires_action`` / ``setup_intent.setup_failed`` /
  ``setup_intent.canceled`` → ``mandates.apply_setup_intent`` (active, verification pending,
  failed) for the mandate of that setup intent;
- ``mandate.updated`` with ``status: inactive`` (the payer cancelled the PAD agreement with their
  bank or Stripe) → the mandate ends ``revoked``;
- ``payment_method.detached`` (the payment method was removed at Stripe) → the mandate ends
  ``revoked`` (unless the organisation removed it itself, T10: already ``removed``).

``end_mandate(mandate, reason)``: status ``revoked`` with the time and reason; when the contact has
no other active mandate its **automatic collection is turned off** (contact-level
``auto_collect = False``) — nothing is charged to a method that no longer exists —, and the
organisation's owners and admins are told (``payments.mandate_revoked``, in-app + email);
audited ``payments.mandate.revoked``.
"""

from __future__ import annotations

import logging
from typing import Any

from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.audit.service import record
from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text

from .mandates import apply_setup_intent
from .models import ConnectEvent, MandateStatus, PaymentMandate
from .processing import register_handler

logger = logging.getLogger("numo9.payments")
REVOKED_EVENT = "payments.mandate_revoked"
LIVE = (MandateStatus.SETUP_PENDING, MandateStatus.VERIFICATION_PENDING, MandateStatus.ACTIVE)

register_event(
    REVOKED_EVENT, NotificationCategory.SYSTEM, title_key="notifications.payments.mandate_revoked"
)
register_text(
    "notifications.payments.mandate_revoked",
    _("%(customer)s's automatic payment method was cancelled"),
    _(
        "The %(method)s on file for %(customer)s (%(shown)s) can't be charged any more. Automatic "
        "collection is turned off for them; send a new setup link from the contact to resume."
    ),
)


def _setup_mandate(event: ConnectEvent) -> PaymentMandate | None:
    intent = str(event.data_object.get("id") or "")
    if not intent.startswith("seti_"):
        return None
    found: PaymentMandate | None = (
        PaymentMandate.objects.select_related("gateway", "contact", "organisation")
        .filter(setup_intent_id=intent, gateway_id=event.gateway_id)
        .first()
    )
    return found


@register_handler(
    "setup_intent.succeeded",
    "setup_intent.requires_action",
    "setup_intent.setup_failed",
    "setup_intent.canceled",
)
def setup_intent_changed(event: ConnectEvent) -> None:
    mandate = _setup_mandate(event)
    if mandate is None:
        logger.info("payments.setup_intent.unknown", extra={"event": event.event_id})
        return
    intent = dict(event.data_object)
    if event.type == "setup_intent.setup_failed" and not intent.get("last_setup_error"):
        intent["last_setup_error"] = {"code": "setup_failed"}
    apply_setup_intent(mandate, intent)


def end_mandate(mandate: PaymentMandate, reason: str) -> PaymentMandate:
    from numo9.notifications.services import notify

    from .handlers import recipients
    from .preferences import set_auto_collect

    row: PaymentMandate = PaymentMandate.objects.select_for_update().get(pk=mandate.pk)
    if row.status not in LIVE:
        return row
    row.status = MandateStatus.REVOKED
    row.revoked_at, row.revoked_reason = timezone.now(), reason[:40]
    row.save(update_fields=["status", "revoked_at", "revoked_reason", "updated_at"])
    contact = row.contact
    others = PaymentMandate.objects.filter(contact=contact, status=MandateStatus.ACTIVE).exists()
    if not others:
        set_auto_collect(row.organisation, False, contact=contact)
    shown = f"{row.bank_name} •••• {row.display_last4}".strip() if row.display_last4 else "—"
    notify(
        REVOKED_EVENT,
        recipients(row.organisation),
        params={
            "customer": contact.display_name,
            "method": str(row.get_method_display()).lower(),
            "shown": shown,
        },
        link=f"/o/{row.organisation.public_id}/contacts/{contact.public_id}",
        organisation=row.organisation,
    )
    record(
        "payments.mandate.revoked",
        obj=contact,
        meta={"mandate": str(row.public_id), "reason": reason, "auto_collect_off": not others},
        actor=None,
    )
    return row


@register_handler("mandate.updated")
def mandate_updated(event: ConnectEvent) -> None:
    obj: dict[str, Any] = event.data_object
    if str(obj.get("status") or "") != "inactive":
        return
    mandate_id = str(obj.get("id") or "")
    method = obj.get("payment_method")
    method_id = str((method.get("id") if isinstance(method, dict) else method) or "")
    rows = PaymentMandate.objects.filter(gateway_id=event.gateway_id, status__in=LIVE)
    found = (rows.filter(mandate_id=mandate_id).first() if mandate_id else None) or (
        rows.filter(payment_method_id=method_id).first() if method_id else None
    )
    if found is not None:
        end_mandate(found, "revoked_by_customer")


@register_handler("payment_method.detached")
def payment_method_detached(event: ConnectEvent) -> None:
    method_id = str(event.data_object.get("id") or "")
    if not method_id.startswith("pm_"):
        return
    for row in PaymentMandate.objects.filter(
        gateway_id=event.gateway_id, payment_method_id=method_id, status__in=LIVE
    ):
        end_mandate(row, "detached")
