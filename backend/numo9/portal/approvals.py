"""The portal's approvals (O-05-T03 list; O-05-T11 adds the actions).

``pending(user, organisation)`` — everything waiting for approval that the person may approve or
submitted, in the C-04 inbox item shape (``rbac.inbox.item``: kind, id, title, subtitle, amount,
date, can_approve, blocked ``self`` / ``limit`` / ``no_limit``, limit):

- the **approvals inbox** (``rbac.inbox.inbox``: bills, purchase orders, expense claims, journals,
  time — each kind gated by its feature and permission, A-03 limits applied by its module);
- **pay runs** submitted for approval (N-02), for people with ``payroll.runs.approve`` — the limit
  is the person's pay-run limit on the run's approval amount (gross + employer cost); the preparer
  never approves;
- **sales invoices** awaiting approval (D-03a), for people with ``sales.invoices.approve`` — never
  the person who wrote or submitted it; within their invoice limit when they have one.

Tax payments have their own feed source (G-09 ``portal_summary``) and engagements are approved by
signing their letter (O-02).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.rbac.approvals import effective_limit
from numo9.rbac.inbox import inbox, item
from numo9.rbac.models import ApprovalDocumentType
from numo9.rbac.resolver import has_perm

PAY_RUN_FEATURE = "payroll.core.write"
PAY_RUN_PERMISSION = "payroll.runs.approve"
INVOICE_FEATURE = "accounting.sales_invoices.approve"
INVOICE_PERMISSION = "sales.invoices.approve"


def _allows(organisation: Any, feature: str) -> bool:
    from numo9.catalogue.entitlements import get_resolver

    return bool(get_resolver().allows(organisation, feature))


def _blocked(
    mine: bool, limit: Decimal | None, amount: Decimal, *, needs_limit: bool
) -> str | None:
    if mine:
        return "self"
    if limit is None:
        return "no_limit" if needs_limit else None
    return "limit" if amount > limit else None


def pay_run_items(user: Any, organisation: Any) -> list[dict[str, Any]]:
    from numo9.payroll.notifications import preparers
    from numo9.payroll.run_models import PayRun, PayRunStatus

    if not (
        _allows(organisation, PAY_RUN_FEATURE) and has_perm(user, organisation, PAY_RUN_PERMISSION)
    ):
        return []
    limit = effective_limit(user, ApprovalDocumentType.PAY_RUN, organisation=organisation)
    out: list[dict[str, Any]] = []
    for run in PayRun.objects.filter(status=PayRunStatus.SUBMITTED).order_by("submitted_at", "pk"):
        amount = Decimal(run.approval_amount)
        mine = any(getattr(p, "pk", None) == user.pk for p in preparers(run))
        out.append(
            item(
                kind="pay_run",
                id=str(run.public_id),
                title=_("Pay run paid on %(date)s") % {"date": run.pay_date.isoformat()},
                subtitle=_("Period %(start)s to %(end)s")
                % {"start": run.period_start.isoformat(), "end": run.period_end.isoformat()},
                amount=amount,
                date=run.pay_date,
                url=f"/o/{organisation.public_id}/payroll/runs/{run.public_id}",
                submitted_by=None,
                submitted_at=run.submitted_at,
                created_by=None,
                blocked=_blocked(mine, limit, amount, needs_limit=True),
                limit=limit,
            )
        )
    return out


def invoice_items(user: Any, organisation: Any) -> list[dict[str, Any]]:
    from numo9.sales.models import Invoice, InvoiceStatus

    if not (
        _allows(organisation, INVOICE_FEATURE) and has_perm(user, organisation, INVOICE_PERMISSION)
    ):
        return []
    limit = effective_limit(user, ApprovalDocumentType.INVOICE, organisation=organisation)
    out: list[dict[str, Any]] = []
    rows = (
        Invoice.objects.filter(status=InvoiceStatus.AWAITING_APPROVAL, deleted_at__isnull=True)
        .select_related("contact", "created_by", "submitted_by")
        .order_by("submitted_at", "pk")
    )
    for invoice in rows:
        amount = Decimal(invoice.total)
        mine = user.pk in {invoice.created_by_id, invoice.submitted_by_id}
        out.append(
            item(
                kind="invoice",
                id=str(invoice.public_id),
                title=invoice.contact.display_name,
                subtitle=invoice.number or str(_("Draft invoice")),
                amount=amount,
                date=invoice.date,
                url=f"/o/{organisation.public_id}/sales/invoices/{invoice.public_id}",
                submitted_by=invoice.submitted_by,
                submitted_at=invoice.submitted_at,
                created_by=invoice.created_by,
                blocked=_blocked(mine, limit, amount, needs_limit=False),
                limit=limit,
            )
        )
    return out


def pending(user: Any, organisation: Any) -> list[dict[str, Any]]:
    """The person's approvals (module docstring), oldest submission first."""
    body = inbox(user, organisation, has_perm=lambda key: has_perm(user, organisation, key))
    rows = [
        *body["results"],
        *pay_run_items(user, organisation),
        *invoice_items(user, organisation),
    ]
    rows.sort(key=lambda r: (r["submitted_at"] or "", r["id"]))
    return rows
