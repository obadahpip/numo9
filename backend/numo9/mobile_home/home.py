"""The mobile owner home (Y-02-T03): one request, one envelope per card.

Every figure comes from the K-05 dashboard widget service that the web home uses
(``dashboard.api.widget_body`` → ``dashboard.data`` and the widgets registered by G-09, FN-03,
H-09), so a mobile card always equals its web widget (the tie-out test proves it):

- ``bank_accounts`` — widget ``bank_cash``: every bank, cash, credit-card and line-of-credit
  account with its ledger balance (negative allowed and flagged, F-01/F-07) and the cash total;
- ``money_in_out`` — widget ``cash_in_out`` over 6 months;
- ``invoices_owed`` / ``bills_to_pay`` — widgets ``invoices_owed`` / ``bills_to_pay`` (aged
  totals, overdue, open and overdue counts);
- ``tax_due`` — widget ``taxes_due`` (G-09 Owing tab) plus ``next_due``: the first owing item;
- ``loans`` — widget ``loan_payments`` (FN-03: due this week, overdue) plus the active loans
  (FN-01 register summary: balance, next payment date) and their count;
- ``sku_highlights`` — widget ``top_items_by_margin`` (H-09) plus the open low-stock alerts
  count (H-07);
- ``needs_you`` — the count of the Needs-you list (``needs_you.needs_you``).

Each section is ``{"state": "ok", "data": …}``, or — instead of data — ``{"state": "gated",
"gated": {feature, product, product_name, packages, detail}}`` when the package lacks the card's
feature (U-03 engine, catalogue names), ``{"state": "forbidden", "forbidden": {permission,
detail}}`` when the person's role lacks its permission, or ``{"state": "error", "error": {code,
detail}}`` when it failed. Each section runs in its own savepoint: one failing card never breaks
the others.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import structlog
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.catalogue.drf import CORE, packages_with, product_of
from numo9.catalogue.entitlements import get_resolver
from numo9.catalogue.texts import product_name
from numo9.rbac.resolver import has_perm
from numo9.tenancy.context import org_context

log = structlog.get_logger("numo9.mobile_home")

LOANS_SHOWN = 5
MONTHS = 6


def _widget(key: str, user: Any, organisation: Any, **settings: Any) -> dict[str, Any]:
    """One K-05 widget's body with explicit settings (never the person's saved layout)."""
    from numo9.dashboard.api import widget_body
    from numo9.dashboard.widgets import LIBRARY

    return widget_body(key, user, organisation, LIBRARY[key].clean_settings(settings))


def bank_accounts(user: Any, organisation: Any, today: dt.date) -> dict[str, Any]:
    return _widget("bank_cash", user, organisation)


def money_in_out(user: Any, organisation: Any, today: dt.date) -> dict[str, Any]:
    return _widget("cash_in_out", user, organisation, months=MONTHS)


def invoices_owed(user: Any, organisation: Any, today: dt.date) -> dict[str, Any]:
    return _widget("invoices_owed", user, organisation)


def bills_to_pay(user: Any, organisation: Any, today: dt.date) -> dict[str, Any]:
    return _widget("bills_to_pay", user, organisation)


def tax_due(user: Any, organisation: Any, today: dt.date) -> dict[str, Any]:
    body = _widget("taxes_due", user, organisation)
    items = body.get("items") or []
    body["next_due"] = items[0] if items else None
    return body


def loans(user: Any, organisation: Any, today: dt.date) -> dict[str, Any]:
    from numo9.finance.api import summary
    from numo9.finance.models import Loan, LoanStatus

    body = _widget("loan_payments", user, organisation)
    with org_context(organisation):
        active = list(
            Loan.objects.filter(
                status=LoanStatus.ACTIVE, deleted_at__isnull=True, archived_at__isnull=True
            )
            .select_related("contact")
            .order_by("next_payment_date", "pk")
        )
        rows = [summary(loan) for loan in active[:LOANS_SHOWN]]
    body["active"] = {
        "count": len(active),
        "items": [
            {
                "id": row["id"],
                "label": row["label"],
                "direction": row["direction"],
                "currency": row["currency"],
                "balance": row["balance"],
                "nominal_annual_rate": row["nominal_annual_rate"],
                "next_payment_date": (
                    row["next_payment_date"].isoformat() if row["next_payment_date"] else None
                ),
                "href": f"/o/{organisation.public_id}/finance/loans/{row['id']}",
            }
            for row in rows
        ],
    }
    return body


def sku_highlights(user: Any, organisation: Any, today: dt.date) -> dict[str, Any]:
    from numo9.inventory.reorder_models import AlertStatus, LowStockAlert

    body = _widget("top_items_by_margin", user, organisation)
    with org_context(organisation):
        low = LowStockAlert.objects.filter(status=AlertStatus.OPEN).count()
    body["low_stock"] = {
        "open": low,
        "href": f"/o/{organisation.public_id}/inventory/reorder",
    }
    return body


def needs_you_count(user: Any, organisation: Any, today: dt.date) -> dict[str, Any]:
    from .needs_you import needs_you

    body = needs_you(user, organisation, today)
    return {"count": body["count"], "counts": body["counts"]}


@dataclass(frozen=True)
class Section:
    name: str
    #: The K-05 widget whose feature key gates the card (``None``: never gated).
    widget: str | None
    #: The permission the card's figures need (``None``: everyone who opens the home).
    permission: str | None
    build: Callable[[Any, Any, dt.date], dict[str, Any]]

    @property
    def feature(self) -> str:
        from numo9.dashboard.widgets import LIBRARY

        return CORE if self.widget is None else LIBRARY[self.widget].feature


SECTIONS: tuple[Section, ...] = (
    Section("bank_accounts", "bank_cash", "accounting.banking.view", bank_accounts),
    Section("money_in_out", "cash_in_out", "accounting.banking.view", money_in_out),
    Section("invoices_owed", "invoices_owed", "reports.reports.view", invoices_owed),
    Section("bills_to_pay", "bills_to_pay", "reports.reports.view", bills_to_pay),
    Section("tax_due", "taxes_due", "tax.payments.view", tax_due),
    Section("loans", "loan_payments", "finance.loans.view", loans),
    Section("sku_highlights", "top_items_by_margin", "inventory.analytics.view", sku_highlights),
    Section("needs_you", None, None, needs_you_count),
)
NAMES: tuple[str, ...] = tuple(s.name for s in SECTIONS)


def gate(feature: str) -> dict[str, Any]:
    product = product_of(feature)
    name = product_name(product)
    return {
        "feature": feature,
        "product": product,
        "product_name": name,
        "packages": packages_with(product),
        "detail": _("This comes with %(product)s.") % {"product": name},
    }


def section(item: Section, user: Any, organisation: Any, today: dt.date) -> dict[str, Any]:
    """One card's envelope (module docstring)."""
    feature = item.feature
    if feature != CORE and not get_resolver().allows(organisation, feature):
        return {"state": "gated", "gated": gate(feature)}
    if item.permission and not has_perm(user, organisation, item.permission):
        return {
            "state": "forbidden",
            "forbidden": {
                "permission": item.permission,
                "detail": _("Your role doesn't include what this card shows."),
            },
        }
    try:
        with transaction.atomic():
            data = item.build(user, organisation, today)
    except Exception:
        log.exception("mobile.home.section_failed", section=item.name)
        return {
            "state": "error",
            "error": {
                "code": "mobile.home.section_failed",
                "detail": _("This card couldn't be loaded. Try again."),
            },
        }
    return {"state": "ok", "data": data}


def home(
    user: Any, organisation: Any, today: dt.date, names: list[str] | None = None
) -> dict[str, Any]:
    """The home body: ``{"organisation", "as_of", "computed_at", "sections": {name: envelope}}``
    (``names``: only those sections — a card's retry)."""
    wanted = [s for s in SECTIONS if names is None or s.name in names]
    return {
        "organisation": {"id": str(organisation.public_id), "name": organisation.name},
        "as_of": today.isoformat(),
        "computed_at": timezone.now().isoformat(),
        "sections": {s.name: section(s, user, organisation, today) for s in wanted},
    }
