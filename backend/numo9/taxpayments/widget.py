"""The dashboard tile "Taxes due" (G-09-T32, K-05 widget ``taxes_due``) and the portal's tax
payments data (seam for O-05-T07).

``taxes_due(organisation, user, today)`` — the obligations of the Tax payments screen's **Owing**
tab that can be paid (a balance owing and no payment in flight), computed with the same rules as
``GET obligations/`` (``api.tab_of``; payroll obligations left out without the Payroll product), so
**the tile's total equals the Owing tab's total owing**: count, total, overdue (due before today)
count and total, the first five (label, due date, balance, link opening its review), and the
refunds expected (count and amount — never payable). Registered in the widget library (feature
``tax.payments.read``) and the widget services from ``TaxPaymentsConfig.ready``.

``portal_summary(organisation, user, today)`` — what the client portal's tax payments section
(O-05-T07, not built on this branch) shows: the tile's figures plus the payments **awaiting
approval** with whether this person may approve each (``tax.payments.approve`` and not the
initiator) — the portal's "Approve & pay" entry point into the G-09 flow; view-only otherwise.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext_lazy as _

from numo9.tenancy.context import org_context

from .models import IN_FLIGHT, ZERO, PaymentStatus, TaxObligation, TaxPayment

KEY = "taxes_due"
SHOWN = 5


def _payroll_allowed(organisation: Any) -> bool:
    from numo9.catalogue.entitlements import get_resolver

    from .api import PAYROLL_READ

    return bool(get_resolver().allows(organisation, PAYROLL_READ))


def taxes_due(
    organisation: Any, user: Any, today: dt.date, *, shown: int | None = SHOWN
) -> dict[str, Any]:
    """The tile's figures (module docstring); ``shown`` caps ``items`` (``None``: every owing
    obligation — the mobile Needs-you list, Y-02-T04)."""
    from .api import PAYROLL_KINDS, tab_of

    base = f"/o/{organisation.public_id}/tax/payments"
    with org_context(organisation):
        rows = TaxObligation.objects.filter(deleted_at__isnull=True).order_by("due_date", "kind")
        if not _payroll_allowed(organisation):
            rows = rows.exclude(kind__in=list(PAYROLL_KINDS))
        active = set(
            TaxPayment.objects.filter(status__in=IN_FLIGHT, deleted_at__isnull=True).values_list(
                "obligation_id", flat=True
            )
        )
        owing: list[TaxObligation] = []
        refunds: list[TaxObligation] = []
        for row in rows:
            if row.status == "refund_expected":
                refunds.append(row)
            elif (
                row.pk not in active
                and tab_of(row, None) == "owing"
                and Decimal(row.balance) > ZERO
            ):
                owing.append(row)
    overdue = [row for row in owing if row.due_date < today]
    total = sum((Decimal(row.balance) for row in owing), ZERO)
    return {
        "count": len(owing),
        "amount": f"{total:.2f}",
        "overdue": {
            "count": len(overdue),
            "amount": f"{sum((Decimal(r.balance) for r in overdue), ZERO):.2f}",
        },
        "items": [
            {
                "id": str(row.public_id),
                "label": row.label,
                "kind": row.kind,
                "due_date": row.due_date.isoformat(),
                "balance": f"{Decimal(row.balance):.2f}",
                "overdue": row.due_date < today,
                "href": f"{base}?obligation={row.public_id}",
            }
            for row in (owing if shown is None else owing[:shown])
        ],
        "refunds_expected": {
            "count": len(refunds),
            "amount": f"{-sum((Decimal(r.balance) for r in refunds), ZERO):.2f}",
        },
        "href": base,
    }


def portal_summary(organisation: Any, user: Any, today: dt.date) -> dict[str, Any]:
    from numo9.rbac.resolver import has_perm

    from .permissions import PAYMENTS_APPROVE

    body = taxes_due(organisation, user, today)
    may_approve = bool(
        getattr(user, "is_authenticated", False)
        and has_perm(user, organisation, PAYMENTS_APPROVE.key)
    )
    with org_context(organisation):
        waiting = list(
            TaxPayment.objects.filter(
                status=PaymentStatus.AWAITING_APPROVAL, deleted_at__isnull=True
            )
            .select_related("obligation", "initiated_by")
            .order_by("created_at")
        )
    body["awaiting_approval"] = [
        {
            "id": str(payment.public_id),
            "label": payment.obligation.label,
            "amount": f"{payment.amount:.2f}",
            "due_date": payment.obligation.due_date.isoformat(),
            "initiated_by": payment.initiated_by.name if payment.initiated_by else "",
            "can_approve": may_approve and payment.initiated_by_id != getattr(user, "pk", None),
            "href": f"/o/{organisation.public_id}/tax/payments/{payment.public_id}",
        }
        for payment in waiting
    ]
    return body


def register() -> None:
    """The widget in the K-05 library and its data service."""
    from numo9.dashboard.data import register_service
    from numo9.dashboard.widgets import LIBRARY, WidgetType

    LIBRARY[KEY] = WidgetType(
        KEY,
        _("Taxes due"),
        _("Tax amounts owing to the CRA and Revenu Québec, and refunds expected."),
        "tax.payments.read",
    )
    register_service(KEY, lambda org, user, settings, today: taxes_due(org, user, today))
