"""The engagement started by a service purchase (P-03-T06).

A fulfilment step (``fulfilment.FULFILMENT_STEPS``), after the practice's invoice and payment,
idempotent on ``purchase.engagement``:

- an O-02 **engagement** of the practice with the buying organisation (``create_engagement``,
  without the staff-access check: the client started it), titled with the service, one line with
  the purchase's snapshot — quantity and the **price paid** (when the catalogue price changed
  between checkout and payment, e.g. a PAD debit clearing days later, the line keeps the price paid
  with the reason "Price when bought in the portal");
- **the purchase is the acceptance**: the engagement moves ``proposed → engaged`` with the reason
  "Bought and paid in the portal" (``via="purchase"``), so the staff are told (O-02-T16) and the
  deliverables' tasks start;
- **except when the practice requires a signed engagement letter** — it has its own letter
  template (O-02-T04): then the letter is issued and sent for signature in the portal
  (``send_for_signature``: ``awaiting_signature``; the owner's signature moves it to ``engaged``,
  O-02-T07). The engagement already knows it was paid: ``invoice_id`` / ``invoice_number`` point
  to the purchase's invoice and ``billed_at`` is set, so it is never billed a second time.
"""

from __future__ import annotations

from typing import Any

from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.context import practice_context

from .models import ServicePurchase


def requires_letter(practice: Any) -> bool:
    from numo9.practice.models import EngagementLetterTemplate

    return EngagementLetterTemplate.objects.for_practice(practice).exists()


def start_engagement(purchase: ServicePurchase) -> Any:
    from numo9.practice.catalogue import price_on, today
    from numo9.practice.engagements import LineInput, create_engagement
    from numo9.practice.models import EngagementStatus
    from numo9.practice.signature_flow import send_for_signature
    from numo9.practice.states import transition

    practice = purchase.practice
    service = purchase.service
    with practice_context(practice):
        listed = price_on(service, today())
        reason = (
            ""
            if listed is not None and listed.amount == purchase.unit_price
            else _("Price when bought in the portal")
        )
        engagement = create_engagement(
            practice,
            purchase.organisation,
            lines=[
                LineInput(
                    service,
                    quantity=purchase.quantity,
                    unit_price=purchase.unit_price,
                    override_reason=reason,
                )
            ],
            title=purchase.description,
            notes=_("Bought in the portal and paid online (invoice %(invoice)s).")
            % {"invoice": purchase.invoice_number},
            check_access=False,
        )
        engagement.invoice_id = getattr(purchase.invoice, "public_id", None)
        engagement.invoice_number = purchase.invoice_number
        engagement.billed_at = purchase.fulfilled_at or timezone.now()
        engagement.save(update_fields=["invoice_id", "invoice_number", "billed_at", "updated_at"])
        if requires_letter(practice):
            send_for_signature(engagement)
        else:
            transition(
                engagement,
                EngagementStatus.ENGAGED,
                reason=_("Bought and paid in the portal: the purchase is the acceptance."),
                via="purchase",
                meta={"purchase": str(purchase.public_id)},
            )
        engagement.refresh_from_db()
    return engagement


def engagement_step(purchase: ServicePurchase) -> None:
    """The fulfilment step (module docstring): once per purchase."""
    if purchase.engagement_id is not None:
        return
    engagement = start_engagement(purchase)
    with practice_context(purchase.practice):
        purchase.engagement = engagement
        purchase.save(update_fields=["engagement", "updated_at"])


def register() -> None:
    from .fulfilment import FULFILMENT_STEPS

    if engagement_step not in FULFILMENT_STEPS:
        FULFILMENT_STEPS.append(engagement_step)
