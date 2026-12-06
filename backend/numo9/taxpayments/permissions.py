"""Permissions of tax payments (G-09), in the Tax module: see obligations and payments; start a
payment (money leaves the organisation within the person's A-03 approval limit); approve a
payment over the initiator's limit (never one's own)."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

PAYMENTS_VIEW = register(
    Permission(
        "tax.payments.view",
        _("See tax amounts owing, tax payments, their statuses and receipts"),
        "tax",
        Risk.LOW,
    )
)

PAYMENTS_INITIATE = register(
    Permission(
        "tax.payments.initiate",
        _("Pay or record tax payments (CRA, Revenu Québec) within the approval limit"),
        "tax",
        Risk.HIGH,
    )
)

PAYMENTS_APPROVE = register(
    Permission(
        "tax.payments.approve",
        _("Approve tax payments over the initiator's approval limit"),
        "tax",
        Risk.CRITICAL,
    )
)
