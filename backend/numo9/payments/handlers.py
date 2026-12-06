"""Connect event handlers for the gateway account (P-01-T07).

- ``account.updated`` — the event's account object is applied to the gateway (enabled flags,
  requirements, capabilities, derived status: ``onboarding.apply_account``). Events can arrive out
  of order: one created before the last account event applied (``account_event_at``) is ignored.
- ``capability.updated`` — the capability's status (``card_payments``, ``acss_debit_payments`` …)
  is stored in ``capabilities`` (the methods screen disables a method whose capability isn't
  active).

When an account **becomes restricted** (Stripe paused charges or payouts, or requirements are past
due) the organisation's owners and admins are told once — in the app and by email
(``payments.gateway_restricted``, mandatory: money stops moving) — with Stripe's requirements in
plain language; ``restricted_notified_at`` keeps it to once per restriction and is cleared when the
account is active again. The settings page and the status card show the banner
(``presentation.banner_for``). A practice's account (P-03) has no organisation members to tell:
its banner shows in the practice's settings; the email is the integration seam
``PRACTICE_NOTIFIERS``.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text

from .models import ConnectEvent, GatewayStatus, PaymentGatewayAccount
from .onboarding import apply_account
from .presentation import requirement_sentences
from .processing import register_handler

logger = logging.getLogger("numo9.payments")

RESTRICTED_EVENT = "payments.gateway_restricted"
RECIPIENT_ROLES: tuple[str, ...] = ("owner", "admin")
#: Practice accounts: callables ``(account) -> None`` telling the practice's admins (P-03 / O-05).
PRACTICE_NOTIFIERS: list[Callable[[PaymentGatewayAccount], None]] = []

register_event(
    RESTRICTED_EVENT,
    NotificationCategory.SYSTEM,
    title_key="notifications.payments.restricted",
    mandatory=True,
)
register_text(
    "notifications.payments.restricted",
    _("Stripe needs information before you can keep accepting online payments"),
    _(
        "Stripe has limited your account (%(account)s). Still needed: %(items)s. Finish setup in "
        "Settings ▸ Payments — customers can't pay online until it's done."
    ),
)


def recipients(organisation: Any) -> list[Any]:
    from numo9.tenancy.models import OrganisationMember

    return [
        member.user
        for member in OrganisationMember.objects.filter(
            organisation=organisation, role__in=RECIPIENT_ROLES
        )
        .select_related("user")
        .order_by("id")
    ]


def settings_link(account: PaymentGatewayAccount) -> str:
    if account.organisation_id:
        return f"/o/{account.organisation.public_id}/settings/payments"  # type: ignore[union-attr]
    return f"/p/{account.practice.public_id}/settings/payments"  # type: ignore[union-attr]


def notify_restricted(account: PaymentGatewayAccount) -> int:
    """Tell the owners and admins once per restriction; returns how many people were told."""
    from numo9.notifications.services import notify

    if account.restricted_notified_at is not None:
        return 0
    told = 0
    if account.organisation_id:
        items = requirement_sentences(account.past_due or account.currently_due)
        sent = notify(
            RESTRICTED_EVENT,
            recipients(account.organisation),
            params={
                "account": account.masked_account,
                "items": "; ".join(items) or str(_("see Settings ▸ Payments")),
            },
            link=settings_link(account),
            organisation=account.organisation,
        )
        told = len({person.pk for person, _channel, _result in sent.deliveries})
    else:
        for notifier in PRACTICE_NOTIFIERS:
            notifier(account)
    account.restricted_notified_at = timezone.now()
    account.save(update_fields=["restricted_notified_at", "updated_at"])
    logger.info("payments.gateway.restricted", extra={"gateway": str(account.public_id)})
    return told


def after_status_change(account: PaymentGatewayAccount, before: str) -> None:
    """Restricted → tell people (once); active again → reset the "told" mark."""
    if account.status == GatewayStatus.RESTRICTED and before != GatewayStatus.RESTRICTED:
        notify_restricted(account)
    elif account.status == GatewayStatus.ACTIVE and account.restricted_notified_at is not None:
        account.restricted_notified_at = None
        account.save(update_fields=["restricted_notified_at", "updated_at"])


def _locked(event: ConnectEvent) -> PaymentGatewayAccount | None:
    if event.gateway_id is None:
        return None
    return PaymentGatewayAccount.objects.select_for_update().filter(pk=event.gateway_id).first()


@register_handler("account.updated")
def account_updated(event: ConnectEvent) -> None:
    account = _locked(event)
    if account is None or not account.is_active:
        return
    if account.account_event_at is not None and event.stripe_created < account.account_event_at:
        logger.info("payments.account.out_of_order", extra={"event": event.event_id})
        return
    account.account_event_at = event.stripe_created
    before = apply_account(account, event.data_object)
    after_status_change(account, before)


@register_handler("capability.updated")
def capability_updated(event: ConnectEvent) -> None:
    account = _locked(event)
    capability = event.data_object
    name = str(capability.get("id") or "")
    if account is None or not account.is_active or not name:
        return
    capabilities = dict(account.capabilities or {})
    capabilities[name] = str(capability.get("status") or "")
    account.capabilities = capabilities
    account.save(update_fields=["capabilities", "updated_at"])
