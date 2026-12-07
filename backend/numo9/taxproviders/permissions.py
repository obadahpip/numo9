"""Permissions of the tax-payment route (P-06-T15), in the Tax module: see the route and test the
provider connection; change the route (it decides how money leaves the organisation)."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

ROUTE_VIEW = register(
    Permission(
        "tax.payment_route.view",
        _("See how tax payments are sent (provider, bank file or assisted) and test the provider"),
        "tax",
        Risk.LOW,
    )
)

ROUTE_MANAGE = register(
    Permission(
        "tax.payment_route.manage",
        _("Choose how tax payments are sent and the bank account they leave from"),
        "tax",
        Risk.HIGH,
    )
)
