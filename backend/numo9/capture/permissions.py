"""Permissions of receipt and bill capture (E-05-T14).

Confirming also needs the permission of what is created (``purchases.bills.write`` for a bill,
``purchases.expenses.own`` for an expense claim, ``assets.manage`` for a fixed asset), checked
when the kind is known."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

CAPTURE_VIEW = register(
    Permission(
        "documents.capture.view",
        _("See the capture inbox: receipts and bills read from documents, with their confidence"),
        "documents",
        Risk.LOW,
    )
)
CAPTURE_CONFIRM = register(
    Permission(
        "documents.capture.confirm",
        _("Confirm, dismiss or re-read captured receipts and bills (makes drafts only)"),
        "documents",
        Risk.MEDIUM,
    )
)
