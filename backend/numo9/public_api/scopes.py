"""Scope catalogue of the public API (W-01-T04 names, T07 enforcement; ADR-0019 § Scopes).

Each scope belongs to one U-01 **product**: a credential holding the scope may call the
operations that declare it, and only while the organisation's package includes the product
(402 otherwise). The UI groups scopes by product (W-01-T28) and the OAuth consent screen names
the products, never the raw scope strings.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _


@dataclass(frozen=True)
class Scope:
    name: str
    product: str  # U-01 product code
    access: str  # "read" | "write" | "manage"
    label: Promise
    description: Promise


SCOPES: dict[str, Scope] = {
    s.name: s
    for s in (
        Scope(
            "accounting:read",
            "accounting",
            "read",
            _("Accounting — read"),
            _(
                "Read the organisation, accounts, contacts, items, invoices, bills, payments, "
                "journals, bank transactions and reports"
            ),
        ),
        Scope(
            "accounting:write",
            "accounting",
            "write",
            _("Accounting — write"),
            _(
                "Create and change contacts, items, invoices (as revisions once posted), bills "
                "and payments"
            ),
        ),
        Scope("tax:read", "tax", "read", _("Tax — read"), _("Read tax codes and tax payments")),
        Scope(
            "payroll:read",
            "payroll",
            "read",
            _("Payroll — read"),
            _("Read pay-run summaries (no SIN or bank details)"),
        ),
        Scope(
            "inventory:read",
            "inventory",
            "read",
            _("Inventory — read"),
            _("Read stock levels and stock movements"),
        ),
        Scope(
            "inventory:write",
            "inventory",
            "write",
            _("Inventory — write"),
            _("Create and change inventory items"),
        ),
        Scope("finance:read", "finance", "read", _("Finance — read"), _("Read loans")),
        Scope(
            "bank_statements:write",
            "accounting",
            "write",
            _("Bank statements — import"),
            _(
                "Read bank accounts (name, currency, last four digits) and import bank statement "
                "lines — duplicates are skipped, nothing is reconciled or posted"
            ),
        ),
        Scope(
            "files:write",
            "accounting",
            "write",
            _("Files — upload"),
            _("Upload attachments to records and the documents inbox"),
        ),
        Scope(
            "webhooks:manage",
            "accounting",
            "manage",
            _("Webhooks — manage"),
            _("Add, change and remove webhook endpoints"),
        ),
    )
}


def unknown(scopes: list[str] | tuple[str, ...]) -> list[str]:
    return [s for s in scopes if s not in SCOPES]
