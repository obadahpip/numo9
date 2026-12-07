"""Permissions of online payments (P-01-T13), in the Settings area.

- ``payments.gateway.view`` — see the online-payments status (Settings ▸ Payments, the status
  card); owners, admins and the accountant delegates have it like other settings views;
- ``payments.gateway.manage`` — connect / disconnect Stripe, onboard, choose methods and the
  accounts payments post to: a money surface (the organisation's customers' payments land in the
  account it connects), critical risk.
"""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, Scope, register

GATEWAY_VIEW = register(
    Permission(
        "payments.gateway.view",
        _("See the online-payments status: Stripe connection, requirements, volume and payouts"),
        "settings",
        Risk.LOW,
    )
)
GATEWAY_MANAGE = register(
    Permission(
        "payments.gateway.manage",
        _(
            "Connect or disconnect Stripe, finish onboarding, choose payment methods and the "
            "accounts online payments post to"
        ),
        "settings",
        Risk.CRITICAL,
    )
)

PRACTICE_PAYMENTS_MANAGE = register(
    Permission(
        "practice.payments.manage",
        _(
            "Connect the practice's own Stripe account to sell services to client organisations "
            "(P-03), finish onboarding and see its status"
        ),
        "practice",
        Risk.CRITICAL,
        Scope.PRACTICE,
    )
)

# ---- pay-per-service (P-03-T08): an organisation buys its practice's services in the portal ----
SHOP_VIEW = register(
    Permission(
        "purchases.practice_services.view",
        _("See the services your accountant sells in the portal, and your purchases"),
        "purchases",
        Risk.LOW,
    )
)
SHOP_BUY = register(
    Permission(
        "purchases.practice_services.buy",
        _("Buy services from your accountant in the portal and pay for them online"),
        "purchases",
        Risk.HIGH,
    )
)

# ---- refunds & disputes (P-05-T07) -----------------------------------------------------------
REFUND = register(
    Permission(
        "payments.refund",
        _(
            "Refund online payments (card or pre-authorized debit) to customers, within the "
            "organisation's approval limit for online refunds"
        ),
        "sales",
        Risk.HIGH,
    )
)
DISPUTES_MANAGE = register(
    Permission(
        "payments.disputes.manage",
        _("Respond to card disputes: build and submit the evidence to Stripe"),
        "sales",
        Risk.HIGH,
    )
)
