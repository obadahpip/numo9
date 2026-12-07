"""Pay-per-service checkout (P-03-T03): a Stripe Checkout session on the practice's account.

``quote(service, organisation, day)`` — what buying ``service`` costs ``organisation`` on ``day``:
the catalogue price in force (O-01 ``ensure_purchasable``: archived or unpriced services can't be
bought) and the **tax by place of supply** (G-02): the practice's billing organisation is the
seller — its registrations decide (a practice without a GST/HST registration in force charges no
tax: ``sales.out_of_scope``, like the catalogue's own rule, O-01-T05) — and the buying
organisation's province is where the supply is made (``place_of_supply.resolve`` with the
organisation's physical province as the ship-to: Ontario → HST 13 %, Quebec → GST 5 % + QST
9.975 % when the practice is QST-registered, GST only otherwise). The code version in force on the
day is calculated to the cent by the G-01 calculator (``tax_lines``).

``start_checkout(service, organisation, user, expected_total=…)`` — refuses a service that isn't
portal-visible, archived or unpriced (``payments.shop.unavailable``), an organisation the practice
doesn't actively serve (same answer: it doesn't exist for them), a practice whose Stripe account
can't take payments (``payments.shop.not_onboarded`` — "Contact your accountant to buy") or has no
billing organisation (``payments.shop.no_billing_org``), and a quote that differs from the total
the buyer saw (``payments.shop.price_changed`` with the new quote in the body: the page shows it
and asks again — the price is never changed under the buyer's feet). Then, under a row lock of
the service, the **price is snapshotted** in a ``ServicePurchase`` (status ``open``) and a Checkout
session is created on the practice's connected account (``Stripe-Account``, direct charge): one
line for the service and one per tax component, the methods the practice turned on (cards, PAD
for CAD), success / cancel URLs back to the portal, metadata naming the purchase, and the
**idempotency key** ``numo9-checkout-<org>:<service>:<hash of buyer and price>`` — a double click,
a refresh or a lost response returns the same open session; an expired one gets a fresh key
(``:2``, ``:3`` …). The purchase is audited (``payments.service_purchase.started``) in the
practice's log.
"""

from __future__ import annotations

import datetime as dt
import hashlib
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.i18n.errors import CatalogueError, define
from numo9.tenancy.context import practice_context

from .config import application_fee
from .gateway import gateway_for
from .intents import methods_for
from .models import GatewayStatus, PaymentGatewayAccount, PurchaseStatus, ServicePurchase
from .onboarding import active_gateway

CENT = Decimal("0.01")
#: How long a Checkout session stays open (Stripe allows 30 minutes … 24 hours).
SESSION_HOURS = 24

UNAVAILABLE = define(
    "payments.shop.unavailable",
    _("This service can't be bought in the portal. Contact your accountant."),
    404,
)
NOT_ONBOARDED = define(
    "payments.shop.not_onboarded",
    _(
        "%(practice)s hasn't set up online payments yet, so this service can't be bought here. "
        "Contact your accountant to buy it."
    ),
    409,
)
NO_BILLING_ORG = define(
    "payments.shop.no_billing_org",
    _(
        "%(practice)s hasn't finished setting up its billing, so this service can't be bought "
        "here yet. Contact your accountant."
    ),
    409,
)
PRICE_CHANGED = define(
    "payments.shop.price_changed",
    _(
        "The price of %(service)s changed since you opened the page. The total is now "
        "%(total)s — check it and buy again."
    ),
    409,
)


@dataclass(frozen=True)
class Quote:
    service: Any
    unit_price: Decimal
    quantity: Decimal
    subtotal: Decimal
    tax_code: str
    tax_lines: list[dict[str, str]] = field(default_factory=list)
    tax_total: Decimal = Decimal("0.00")
    province: str = ""
    currency: str = "CAD"

    @property
    def total(self) -> Decimal:
        return self.subtotal + self.tax_total

    def as_dict(self) -> dict[str, Any]:
        return {
            "unit_price": f"{self.unit_price:.2f}",
            "quantity": f"{self.quantity:.2f}",
            "subtotal": f"{self.subtotal:.2f}",
            "tax_code": self.tax_code,
            "tax_lines": self.tax_lines,
            "tax_total": f"{self.tax_total:.2f}",
            "total": f"{self.total:.2f}",
            "currency": self.currency,
            "province": self.province,
        }


def tax_key(practice: Any, books: Any, organisation: Any, day: dt.date) -> tuple[str, str]:
    """(sales code key, province of supply) for a sale by the practice to ``organisation``."""
    from numo9.practice.catalogue import OUT_OF_SCOPE, is_registered
    from numo9.tax.defaults import home_province
    from numo9.tax.place_of_supply import SALES, resolve
    from numo9.tax.supply_context import build_context

    province = home_province(organisation)
    if books is None or not is_registered(practice, day):
        return OUT_OF_SCOPE, province
    context = build_context(
        SALES, day, books, ship_to={"country": "CA", "province": province} if province else None
    )
    resolution = resolve(context)
    return resolution.code or OUT_OF_SCOPE, resolution.province or province


def tax_lines(books: Any, key: str, day: dt.date, net: Decimal) -> tuple[list[dict[str, str]], Any]:
    """The tax lines of ``net`` under the code ``key`` in force on ``day`` in ``books``."""
    from numo9.tax.calculator import calculate
    from numo9.tax.resolver import code_for
    from numo9.tenancy.context import org_context

    if books is None:
        return [], None
    with org_context(books):
        version = code_for(key, "sales", day, books)
        result = calculate(version, net)
        lines = [
            {
                "key": part.key,
                "kind": part.kind,
                "name": str(part.link.component.name),
                "rate": f"{part.rate.normalize():f}",
                "amount": f"{part.amount:.2f}",
            }
            for part in result.components
        ]
    return lines, version


def quote(
    service: Any, organisation: Any, day: dt.date | None = None, quantity: Decimal | int = 1
) -> Quote:
    from numo9.practice.catalogue import ensure_purchasable, today
    from numo9.practice.settings import billing_organisation

    day = day or today()
    price = ensure_purchasable(service, day)
    qty = Decimal(quantity).quantize(CENT)
    net = (price.amount * qty).quantize(CENT)
    books = billing_organisation(service.practice)
    key, province = tax_key(service.practice, books, organisation, day)
    lines, _version = tax_lines(books, key, day, net)
    total_tax = sum((Decimal(line["amount"]) for line in lines), Decimal("0.00"))
    return Quote(
        service=service,
        unit_price=price.amount,
        quantity=qty,
        subtotal=net,
        tax_code=key,
        tax_lines=lines,
        tax_total=total_tax,
        province=province,
        currency=price.currency or "CAD",
    )


def shop_gateway(practice: Any) -> PaymentGatewayAccount | None:
    """The practice's account when it can take payments now, else None (not onboarded)."""
    gateway = active_gateway(practice=practice)
    if (
        gateway is None
        or not gateway.stripe_account_id
        or gateway.status != GatewayStatus.ACTIVE
        or not gateway.charges_enabled
        or not methods_for(gateway, "CAD")
    ):
        return None
    return gateway


def serves(practice: Any, organisation: Any) -> bool:
    from numo9.tenancy.models import PracticeAssignment

    return PracticeAssignment.objects.filter(
        practice=practice, organisation=organisation, active=True
    ).exists()


def check_buyable(service: Any, organisation: Any) -> None:
    from django.core.exceptions import ValidationError

    from numo9.practice.catalogue import ensure_purchasable

    if (
        service is None
        or not service.portal_visible
        or service.deleted_at is not None
        or not serves(service.practice, organisation)
    ):
        raise CatalogueError(UNAVAILABLE)
    try:
        ensure_purchasable(service)
    except ValidationError:
        raise CatalogueError(UNAVAILABLE) from None


def _key(organisation: Any, service: Any, user: Any, offer: Quote) -> str:
    buyer = getattr(user, "public_id", None) or getattr(user, "pk", "anon")
    digest = hashlib.sha256(
        f"{buyer}:{offer.unit_price:.2f}:{offer.quantity:.2f}:{offer.total:.2f}:"
        f"{offer.tax_code}".encode()
    ).hexdigest()[:20]
    return f"{organisation.public_id}:{service.public_id}:{digest}"


def _reusable(purchase: ServicePurchase) -> bool:
    """An open purchase whose session hasn't expired (one past its time is marked expired)."""
    if purchase.status != PurchaseStatus.OPEN:
        return False
    if purchase.expires_at is not None and purchase.expires_at <= timezone.now():
        purchase.status = PurchaseStatus.EXPIRED
        purchase.save(update_fields=["status", "updated_at"])
        return False
    return True


def _cents(amount: Decimal) -> int:
    return int((amount * 100).to_integral_value())


def line_items(offer: Quote) -> list[dict[str, Any]]:
    """The service line and one line per tax component (Stripe shows the tax as charged)."""
    currency = offer.currency.lower()
    items: list[dict[str, Any]] = [
        {
            "quantity": 1,
            "price_data": {
                "currency": currency,
                "unit_amount": _cents(offer.subtotal),
                "product_data": {"name": str(offer.service.name)[:250]},
            },
        }
    ]
    for line in offer.tax_lines:
        items.append(
            {
                "quantity": 1,
                "price_data": {
                    "currency": currency,
                    "unit_amount": _cents(Decimal(line["amount"])),
                    "product_data": {"name": f"{line['name']} {line['rate']} %"[:250]},
                },
            }
        )
    return items


def urls(organisation: Any, service: Any, purchase: ServicePurchase) -> tuple[str, str]:
    from numo9.notifications.channels import absolute_link

    base = f"/o/{organisation.public_id}/portal/services"
    success = absolute_link(f"{base}/purchases/{purchase.public_id}?checkout=success")
    cancel = absolute_link(f"{base}/{service.public_id}?checkout=cancelled")
    return success, cancel


def start_checkout(
    service: Any,
    organisation: Any,
    user: Any,
    *,
    expected_total: Decimal | None = None,
) -> ServicePurchase:
    """Snapshot the price and open (or reuse) the Checkout session (module docstring)."""
    from numo9.audit.service import record
    from numo9.practice.models import Service
    from numo9.practice.settings import billing_organisation

    check_buyable(service, organisation)
    practice = service.practice
    gateway = shop_gateway(practice)
    if gateway is None:
        raise CatalogueError(NOT_ONBOARDED, practice=practice.name)
    books = billing_organisation(practice)
    if books is None:
        raise CatalogueError(NO_BILLING_ORG, practice=practice.name)
    stripe = gateway_for(gateway)
    with practice_context(practice), transaction.atomic():
        Service._base_manager.select_for_update().filter(pk=service.pk).first()
        offer = quote(service, organisation)
        if expected_total is not None and Decimal(expected_total).quantize(CENT) != offer.total:
            error = CatalogueError(
                PRICE_CHANGED, service=service.name, total=f"{offer.total:.2f} {offer.currency}"
            )
            error.extra = {"quote": offer.as_dict()}
            raise error
        base = _key(organisation, service, user, offer)
        key, attempt = base, 1
        existing = ServicePurchase._base_manager.filter(idempotency_key=key).first()
        while existing is not None and not _reusable(existing):
            attempt += 1
            key = f"{base}:{attempt}"
            existing = ServicePurchase._base_manager.filter(idempotency_key=key).first()
        if existing is not None and existing.checkout_session_id:
            return existing
        purchase = existing or ServicePurchase(
            practice=practice,
            organisation=organisation,
            service=service,
            gateway=gateway,
            billing_organisation=books,
            description=str(service.name)[:200],
            billing_type=service.billing_type,
            quantity=offer.quantity,
            unit_price=offer.unit_price,
            subtotal=offer.subtotal,
            currency=offer.currency,
            tax_code=offer.tax_code,
            tax_lines=offer.tax_lines,
            tax_total=offer.tax_total,
            total=offer.total,
            province=offer.province,
            idempotency_key=key,
            created_by=user if getattr(user, "is_authenticated", False) else None,
        )
        purchase.save()
        success, cancel = urls(organisation, service, purchase)
        metadata = {
            "numo9_purchase": str(purchase.public_id),
            "numo9_org": str(organisation.public_id),
            "numo9_practice": str(practice.public_id),
            "numo9_service": str(service.public_id),
            "numo9_key": key,
        }
        expires = int((timezone.now() + dt.timedelta(hours=SESSION_HOURS)).timestamp())
        session = stripe.create_checkout_session(
            gateway.stripe_account_id,
            line_items=line_items(offer),
            currency=offer.currency,
            methods=methods_for(gateway, offer.currency),
            metadata=metadata,
            success_url=success,
            cancel_url=cancel,
            idempotency_key=f"numo9-checkout-{key}",
            customer_email=str(getattr(user, "email", "") or ""),
            client_reference_id=str(purchase.public_id),
            expires_at=expires,
            application_fee=application_fee(_cents(offer.total)),
        )
        purchase.checkout_session_id = str(session["id"])
        purchase.checkout_url = str(session.get("url") or "")[:2000]
        stamp = session.get("expires_at") or expires
        purchase.expires_at = dt.datetime.fromtimestamp(int(stamp), tz=dt.UTC)
        purchase.save(
            update_fields=["checkout_session_id", "checkout_url", "expires_at", "updated_at"]
        )
        record(
            "payments.service_purchase.started",
            obj=purchase,
            organisation=None,
            practice=practice,
            object_type="payments.ServicePurchase",
            object_id=str(purchase.public_id),
            object_label=purchase.description,
            meta={
                "organisation": str(organisation.public_id),
                "total": f"{purchase.total:.2f}",
                "tax_code": purchase.tax_code,
                "session": purchase.checkout_session_id,
            },
            actor=user,
        )
    return purchase
