"""Payment mandates: the public setup link and the SetupIntent flow (P-04-T04), applying what
Stripe says about a setup (T05).

**Setup link.** ``send_setup_link(contact, user)`` → ``(mandate, url)``: a ``PaymentMandate`` row
in ``setup_pending`` with a random 256-bit token (only its SHA-256 stored, like a pay link), valid
``SETUP_DAYS`` days; older unused links of the contact stop working; the contact's billing people
are emailed (``payment_mandate_setup``, their language, the organisation's sender). The URL is
``/mandate/<token>`` (no sign-in: the token is the credential).

**Setup.** ``start_setup(mandate, method)`` — on the public page, once the payer picks *bank
account (PAD)* or *card*: the contact's Stripe Customer (``customers.ensure_customer``), then ONE
SetupIntent on the connected account for off-session use — ACSS Debit (CAD, Stripe shows the
Canadian PAD agreement and verifies the account instantly or by micro-deposits) or card — with the
idempotency key ``numo9-setup-<mandate>-<method>`` (a refresh or second tab gets the same one);
answers the client secret for Stripe.js. Card or bank details never reach Numo9.

**Outcome.** ``apply_setup_intent(mandate, intent)`` — from the ``setup_intent.*`` webhooks (T05)
or the page's status poll: ``succeeded`` → ``active`` (payment method, mandate, last 4 digits and
bank name / card brand — nothing else of the method is kept; an older active mandate of the same
contact and method is ``revoked`` "replaced"); ``requires_action`` with micro-deposits →
``verification_pending``; a setup error or cancellation → ``failed``.
"""

from __future__ import annotations

import datetime as dt
import logging
import secrets
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.audit.service import record
from numo9.i18n.errors import CatalogueError, define
from numo9.tenancy.context import org_context

from .models import MandateMethod, MandateStatus, PaymentMandate, PaymentMethod
from .paylinks import hash_token

logger = logging.getLogger("numo9.payments")
SETUP_DAYS = 14
EMAIL_KIND = "payments.mandate_setup"

NOT_AVAILABLE = define(
    "payments.mandate.unavailable",
    _("Automatic payments can't be set up right now: online payments aren't active."),
    409,
)
LINK_DONE = define(
    "payments.mandate.link_done",
    _("This setup link no longer works. Ask %(organisation)s for a new one."),
    409,
)
METHOD_INVALID = define(
    "payments.mandate.method_invalid", _("Choose a bank account (PAD) or a card.")
)


def setup_url(token: str) -> str:
    return f"{settings.FRONTEND_URL}/mandate/{token}"


def methods_offered(gateway: Any) -> list[str]:
    """What the payer can choose: PAD when the organisation turned it on, cards when on."""
    enabled = set(gateway.methods_enabled or []) if gateway is not None else set()
    offered = []
    if PaymentMethod.ACSS_DEBIT in enabled:
        offered.append(MandateMethod.ACSS_DEBIT.value)
    if PaymentMethod.CARD in enabled:
        offered.append(MandateMethod.CARD.value)
    return offered


def _recipients(contact: Any) -> list[str]:
    people = contact.people.filter(include_in_emails=True, deleted_at__isnull=True).exclude(
        email=""
    )
    return list(dict.fromkeys(people.order_by("-is_primary", "pk").values_list("email", flat=True)))


def _email(mandate: PaymentMandate, url: str) -> int:
    from numo9.documents.formatting import format_date
    from numo9.notifications.mail import queue_email
    from numo9.notifications.templating import render_email
    from numo9.orgsettings.service import get_settings

    contact, organisation = mandate.contact, mandate.organisation
    recipients = _recipients(contact)
    if not recipients:
        return 0
    locale = (contact.language or "en-ca").lower()
    org_settings = get_settings(organisation)
    expires = mandate.setup_expires_at or timezone.now()
    context = {
        "organisation": org_settings.legal_name or org_settings.display_name or organisation.name,
        "contact": contact.legal_name or contact.display_name,
        "link": url,
        "expires": format_date(timezone.localdate(expires), locale),
    }
    email = render_email(
        "payment_mandate_setup", context, language=locale, organisation=organisation
    )
    for address in recipients:
        queue_email(
            address,
            email.subject,
            email.text,
            html=email.html,
            organisation=organisation,
            kind=EMAIL_KIND,
            language=email.language,
            metadata={"contact": str(contact.public_id)},
        )
    return len(recipients)


def send_setup_link(
    contact: Any, user: Any = None, *, email: bool = True
) -> tuple[PaymentMandate, str]:
    """A new setup link for the contact (module docstring)."""
    from .intents import payable_gateway

    organisation = contact.organisation
    gateway = payable_gateway(organisation)
    if gateway is None or not methods_offered(gateway):
        raise CatalogueError(NOT_AVAILABLE)
    token = secrets.token_urlsafe(32)
    now = timezone.now()
    with org_context(organisation), transaction.atomic():
        PaymentMandate.objects.filter(
            contact=contact, status=MandateStatus.SETUP_PENDING, setup_expires_at__gt=now
        ).update(setup_expires_at=now, updated_at=now)
        mandate = PaymentMandate.objects.create(
            organisation=organisation,
            contact=contact,
            gateway=gateway,
            method=methods_offered(gateway)[0],
            setup_token_hash=hash_token(token),
            setup_token_hint=token[-4:],
            setup_expires_at=now + dt.timedelta(days=SETUP_DAYS),
            created_by=user if getattr(user, "is_authenticated", False) else None,
        )
        url = setup_url(token)
        sent = _email(mandate, url) if email else 0
        record(
            "payments.mandate.setup_link_sent",
            obj=contact,
            meta={"mandate": str(mandate.public_id), "emails": sent},
            actor=user if getattr(user, "is_authenticated", False) else None,
        )
    return mandate, url


def find_by_token(token: str) -> PaymentMandate | None:
    if not token or len(token) < 20 or len(token) > 100:
        return None
    found: PaymentMandate | None = (
        PaymentMandate._base_manager.select_related("organisation", "contact", "gateway")
        .filter(setup_token_hash=hash_token(token), deleted_at__isnull=True)
        .first()
    )
    return found


def link_state(mandate: PaymentMandate, now: dt.datetime | None = None) -> str:
    """``ready`` (can be set up), ``verification_pending``, ``active`` (done), ``expired``
    (expired, replaced, failed, revoked or removed)."""
    if mandate.status in (MandateStatus.ACTIVE, MandateStatus.VERIFICATION_PENDING):
        return str(mandate.status)
    if mandate.status != MandateStatus.SETUP_PENDING:
        return "expired"
    expires = mandate.setup_expires_at
    if expires is not None and expires <= (now or timezone.now()):
        return "expired"
    return "ready"


def start_setup(mandate: PaymentMandate, method: str) -> str:
    """The SetupIntent's client secret for the chosen method (module docstring)."""
    from .customers import ensure_customer
    from .gateway import gateway_for
    from .intents import payable_gateway

    organisation = mandate.organisation
    if link_state(mandate) != "ready":
        raise CatalogueError(LINK_DONE, organisation=organisation.name)
    gateway = payable_gateway(organisation)
    if gateway is None:
        raise CatalogueError(NOT_AVAILABLE)
    if method not in methods_offered(gateway):
        raise CatalogueError(METHOD_INVALID)
    customer = ensure_customer(mandate.contact, gateway)
    stripe = gateway_for(gateway)
    intent = stripe.create_setup_intent(
        gateway.stripe_account_id,
        customer=customer.customer_id,
        methods=[method],
        metadata={
            "numo9_org": str(organisation.public_id),
            "numo9_contact": str(mandate.contact.public_id),
            "numo9_mandate": str(mandate.public_id),
        },
        idempotency_key=f"numo9-setup-{mandate.public_id}-{method}",
    )
    with org_context(organisation):
        PaymentMandate.objects.filter(pk=mandate.pk).update(
            gateway=gateway,
            method=method,
            stripe_customer_id=customer.customer_id,
            setup_intent_id=str(intent["id"]),
            updated_at=timezone.now(),
        )
    return str(intent.get("client_secret") or "")


def _display(payment_method: dict[str, Any]) -> tuple[str, str]:
    """Only what the screens show: (last 4 digits, bank name or card brand)."""
    kind = str(payment_method.get("type") or "")
    details = payment_method.get(kind) or {}
    last4 = "".join(ch for ch in str(details.get("last4") or "") if ch.isdigit())[-4:]
    name = str(details.get("bank_name") or details.get("brand") or "").title()
    return last4, name[:80]


def apply_setup_intent(mandate: PaymentMandate, intent: dict[str, Any]) -> PaymentMandate:
    """Stripe's view of the setup → the mandate's status (module docstring)."""
    from .gateway import gateway_for

    status = str(intent.get("status") or "")
    organisation = mandate.organisation
    with org_context(organisation), transaction.atomic():
        row: PaymentMandate = PaymentMandate.objects.select_for_update().get(pk=mandate.pk)
        if row.status in (MandateStatus.REVOKED, MandateStatus.REMOVED, MandateStatus.ACTIVE):
            return row
        if status == "succeeded":
            method_id = intent.get("payment_method")
            method_id = str(method_id.get("id") if isinstance(method_id, dict) else method_id or "")
            details = gateway_for(row.gateway).retrieve_payment_method(
                row.gateway.stripe_account_id, method_id
            )
            last4, name = _display(details)
            now = timezone.now()
            for older in PaymentMandate.objects.select_for_update().filter(
                contact=row.contact, method=row.method, status=MandateStatus.ACTIVE
            ):
                older.status = MandateStatus.REVOKED
                older.revoked_at, older.revoked_reason = now, "replaced"
                older.save(update_fields=["status", "revoked_at", "revoked_reason", "updated_at"])
            mandate_id = intent.get("mandate")
            row.payment_method_id = method_id[:64]
            row.mandate_id = str(
                (mandate_id.get("id") if isinstance(mandate_id, dict) else mandate_id) or ""
            )[:64]
            row.display_last4, row.bank_name = last4, name
            row.status, row.authorized_at = MandateStatus.ACTIVE, now
        elif (
            status == "requires_action"
            and (intent.get("next_action") or {}).get("type") == "verify_with_microdeposits"
        ):
            row.status = MandateStatus.VERIFICATION_PENDING
        elif status == "canceled" or intent.get("last_setup_error"):
            row.status = MandateStatus.FAILED
        else:
            return row
        row.save()
        logger.info(
            "payments.mandate.status",
            extra={"mandate": str(row.public_id), "status": row.status},
        )
    return row


def refresh(mandate: PaymentMandate) -> PaymentMandate:
    """Ask Stripe for the setup intent (the public page's status poll) and apply it."""
    from .gateway import gateway_for

    if not mandate.setup_intent_id or mandate.status not in (
        MandateStatus.SETUP_PENDING,
        MandateStatus.VERIFICATION_PENDING,
    ):
        return mandate
    intent = gateway_for(mandate.gateway).retrieve_setup_intent(
        mandate.gateway.stripe_account_id, mandate.setup_intent_id
    )
    return apply_setup_intent(mandate, intent)


def remove_mandate(mandate: PaymentMandate, user: Any = None) -> PaymentMandate:
    """The organisation removes a payment method on file (P-04-T10): detached at Stripe (when one
    was saved), status ``removed``; with no other active method the contact's automatic collection
    is turned off; audited ``payments.mandate.removed``."""
    from .gateway import gateway_for
    from .preferences import set_auto_collect

    organisation = mandate.organisation
    if mandate.payment_method_id and mandate.status in (
        MandateStatus.ACTIVE,
        MandateStatus.VERIFICATION_PENDING,
    ):
        gateway_for(mandate.gateway).detach_payment_method(
            mandate.gateway.stripe_account_id, mandate.payment_method_id
        )
    with org_context(organisation), transaction.atomic():
        row: PaymentMandate = PaymentMandate.objects.select_for_update().get(pk=mandate.pk)
        if row.status in (MandateStatus.REMOVED, MandateStatus.REVOKED):
            return row
        row.status, row.revoked_at, row.revoked_reason = (
            MandateStatus.REMOVED,
            timezone.now(),
            "removed",
        )
        if row.setup_expires_at is not None:  # an unused setup link stops working too
            row.setup_expires_at = min(row.setup_expires_at, timezone.now())
        row.save()
        others = PaymentMandate.objects.filter(
            contact=row.contact, status=MandateStatus.ACTIVE
        ).exists()
        if not others:
            set_auto_collect(organisation, False, contact=row.contact, user=user)
        record(
            "payments.mandate.removed",
            obj=row.contact,
            meta={"mandate": str(row.public_id), "auto_collect_off": not others},
            actor=user if getattr(user, "is_authenticated", False) else None,
        )
    return row
