"""A contact's Stripe Customer on the connected account (P-04-T03).

``ensure_customer(contact, gateway)`` → ``ConnectCustomer``: the stored one, else a Customer
created at Stripe (``Stripe-Account`` header — on the organisation's account, direct charges)
with the contact's name, its primary billing email and metadata naming the organisation and the
contact, and the idempotency key ``numo9-customer-<gateway>-<contact>``: the same contact always
maps to the same Stripe Customer, even when the first response was lost or two requests raced —
Stripe answers the second call with the first customer and the database keeps one row
(``payments_customer_one_per_contact``).
"""

from __future__ import annotations

from typing import Any

from django.db import IntegrityError, transaction

from numo9.tenancy.context import org_context

from .gateway import gateway_for
from .models import ConnectCustomer


def _email(contact: Any) -> str:
    people = contact.people.filter(include_in_emails=True, deleted_at__isnull=True).exclude(
        email=""
    )
    first = people.order_by("-is_primary", "pk").values_list("email", flat=True).first()
    return str(first or "")


def customer_of(contact: Any, gateway: Any) -> ConnectCustomer | None:
    with org_context(contact.organisation):
        found: ConnectCustomer | None = ConnectCustomer.objects.filter(
            gateway=gateway, contact=contact, deleted_at__isnull=True
        ).first()
        return found


def ensure_customer(contact: Any, gateway: Any) -> ConnectCustomer:
    existing = customer_of(contact, gateway)
    if existing is not None:
        return existing
    organisation = contact.organisation
    with org_context(organisation):
        email = _email(contact)
    made = gateway_for(gateway).create_customer(
        gateway.stripe_account_id,
        name=str(contact.legal_name or contact.display_name)[:250],
        email=email,
        metadata={
            "numo9_org": str(organisation.public_id),
            "numo9_contact": str(contact.public_id),
        },
        idempotency_key=f"numo9-customer-{gateway.public_id}-{contact.public_id}",
    )
    with org_context(organisation):
        row = ConnectCustomer(
            organisation=organisation,
            contact=contact,
            gateway=gateway,
            customer_id=str(made["id"]),
        )
        try:
            with transaction.atomic():
                row.save()
        except IntegrityError:
            raced = customer_of(contact, gateway)
            if raced is None:
                raise
            return raced
    return row
