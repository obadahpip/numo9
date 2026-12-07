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

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from numo9.rbac.approvals import effective_limit
from numo9.rbac.inbox import inbox, item
from numo9.rbac.models import ApprovalDocumentType
from numo9.rbac.resolver import has_perm
from numo9.tenancy.context import org_context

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


# ---- the portal's approvals inbox and its actions (O-05-T11) ----------------------------------

#: kind → (approve permission, approve feature); the person needs both to act from the portal.
KINDS: dict[str, tuple[str, str]] = {
    "bill": ("purchases.bills.approve", "accounting.bills.approve"),
    "purchase_order": ("purchases.orders.approve", "accounting.purchase_orders.approve"),
    "expense_claim": ("purchases.expenses.approve", "accounting.expense_claims.approve"),
    "pay_run": (PAY_RUN_PERMISSION, PAY_RUN_FEATURE),
    "invoice": (INVOICE_PERMISSION, INVOICE_FEATURE),
    "tax_payment": ("tax.payments.approve", "tax.payments.write"),
    "engagement": ("organisation.profile.view", "portal.requests.write"),
}
#: Kinds the portal can reject (send back / cancel / decline) — the others open in the app.
REJECTABLE = frozenset({"bill", "expense_claim", "pay_run", "invoice", "tax_payment", "engagement"})


class Unsupported(Exception):
    """The kind can't be decided from the portal (journals, time: open them in the app)."""


def tax_items(user: Any, organisation: Any) -> list[dict[str, Any]]:
    from numo9.contacts.models import organisation_today
    from numo9.taxpayments.models import TaxPayment
    from numo9.taxpayments.widget import portal_summary

    if not (
        _allows(organisation, "tax.payments.read")
        and has_perm(user, organisation, "tax.payments.view")
    ):
        return []
    summary = portal_summary(organisation, user, organisation_today(organisation))
    limit = effective_limit(user, ApprovalDocumentType.TAX_PAYMENT, organisation=organisation)
    out: list[dict[str, Any]] = []
    for row in summary["awaiting_approval"]:
        amount = Decimal(row["amount"])
        payment = (
            TaxPayment.objects.filter(public_id=row["id"]).select_related("initiated_by").first()
        )
        mine = payment is not None and payment.initiated_by_id == user.pk
        blocked = "self" if mine else None
        if blocked is None and not row["can_approve"]:
            blocked = "permission"
        if blocked is None:
            blocked = _blocked(False, limit, amount, needs_limit=True)
        out.append(
            item(
                kind="tax_payment",
                id=row["id"],
                title=row["label"],
                subtitle=_("Started by %(person)s") % {"person": row["initiated_by"] or "—"},
                amount=amount,
                date=dt.date.fromisoformat(row["due_date"]),
                url=row["href"],
                submitted_by=None,
                submitted_at=payment.created_at if payment else None,
                created_by=None,
                blocked=blocked,
                limit=limit,
            )
        )
    return out


def engagement_items(user: Any, organisation: Any) -> list[dict[str, Any]]:
    from numo9.practice.signature_flow import is_owner, pending_signatures

    if not _allows(organisation, "portal.requests.read"):
        return []
    owner = is_owner(user, organisation)
    out: list[dict[str, Any]] = []
    for letter in pending_signatures(organisation).order_by("sent_at", "pk"):
        engagement = letter.engagement
        row = item(
            kind="engagement",
            id=str(letter.public_id),
            title=engagement.title,
            subtitle=_("%(practice)s · version %(version)s")
            % {"practice": engagement.practice.name, "version": letter.version},
            amount=Decimal(0),
            date=letter.sent_at.date() if letter.sent_at else None,
            url=f"/portal/{organisation.public_id}/documents/sign/{letter.public_id}",
            submitted_by=None,
            submitted_at=letter.sent_at,
            created_by=None,
            blocked=None if owner else "owner_only",
            limit=None,
        )
        row["sign"] = True  # approving an engagement is signing its letter (O-05-T12)
        out.append(row)
    return out


def portal_inbox(user: Any, organisation: Any) -> dict[str, Any]:
    """Everything the portal's "To approve" lists: ``pending`` + tax payments + engagement
    letters; each item says whether it can be rejected here and, for others, opens in the app."""
    rows = [
        *pending(user, organisation),
        *tax_items(user, organisation),
        *engagement_items(user, organisation),
    ]
    for row in rows:
        row["portal"] = row["kind"] in KINDS
        row["can_reject"] = row["kind"] in REJECTABLE and row["can_approve"]
    rows.sort(key=lambda r: (r["submitted_at"] or "", r["id"]))
    return {
        "results": rows,
        "counts": {
            "total": len(rows),
            "can_approve": sum(1 for r in rows if r["can_approve"]),
        },
    }


def _send_back_to_draft(document: Any, user: Any, reason: str, event: str) -> Any:
    """Awaiting approval → draft with the reason (bills and invoices have no reject of their own:
    the writer fixes and submits again); audited."""
    from numo9.audit.service import record

    model = type(document)
    with org_context(document.organisation), transaction.atomic():
        locked = model._base_manager.select_for_update().get(pk=document.pk)
        if locked.status != "awaiting_approval":
            raise ValidationError(
                _("Only a document awaiting approval can be sent back."),
                code="portal.approval.not_waiting",
            )
        authors = {locked.created_by_id, locked.submitted_by_id} - {None}
        if user.pk in authors:
            raise ValidationError(
                _("You wrote or submitted it: someone else decides."),
                code="portal.approval.self",
            )
        locked.status = "draft"
        locked.submitted_by = None
        locked.submitted_at = None
        locked.save(update_fields=["status", "submitted_by", "submitted_at", "updated_at"])
        record(
            event,
            obj=locked,
            organisation=locked.organisation,
            changes={"status": ["awaiting_approval", "draft"], "reason": [None, reason]},
            actor=user,
        )
        return locked


def _find(kind: str, public_id: Any) -> Any:
    from numo9.payroll.run_models import PayRun
    from numo9.practice.models import EngagementLetter
    from numo9.purchases.models import Bill, ExpenseClaim, PurchaseOrder
    from numo9.sales.models import Invoice
    from numo9.taxpayments.models import TaxPayment

    models: dict[str, Any] = {
        "bill": Bill,
        "purchase_order": PurchaseOrder,
        "expense_claim": ExpenseClaim,
        "pay_run": PayRun,
        "invoice": Invoice,
        "tax_payment": TaxPayment,
    }
    if kind == "engagement":
        from numo9.tenancy.context import current_org

        return (
            EngagementLetter._base_manager.filter(
                public_id=public_id, engagement__organisation=current_org()
            )
            .select_related("engagement", "engagement__practice")
            .first()
        )
    model = models[kind]
    return model.objects.filter(public_id=public_id).first()


def decide(
    kind: str, public_id: Any, user: Any, organisation: Any, *, approve: bool, reason: str = ""
) -> Any:
    """Approve or reject one item through its module's own service (A-03 limits, segregation of
    duties and state rules are theirs): raises ``LookupError`` (unknown), ``PermissionError``
    (the person may not decide this kind), ``Unsupported`` (decide it elsewhere),
    ``ApprovalLimitExceeded`` (above the limit: 403 naming who may) or a ``ValidationError``."""
    if kind not in KINDS:
        raise Unsupported(kind)
    permission, feature = KINDS[kind]
    if not (_allows(organisation, feature) and has_perm(user, organisation, permission)):
        raise PermissionError(kind)
    row = _find(kind, public_id)
    if row is None:
        raise LookupError(public_id)
    note = " ".join((reason or "").split())[:500]
    if not approve and kind not in REJECTABLE:
        raise Unsupported(kind)
    if not approve and not note:
        raise ValidationError(_("Say why, so they can fix it."), code="portal.approval.reason")
    if kind == "bill":
        from numo9.purchases.bill_posting import approve as approve_bill

        if approve:
            return approve_bill(row, user)
        return _send_back_to_draft(row, user, note, "purchases.bill.sent_back")
    if kind == "invoice":
        from numo9.sales.approvals import approve_waiting

        if approve:
            return approve_waiting(row, user)
        return _send_back_to_draft(row, user, note, "sales.invoice.sent_back")
    if kind == "purchase_order":
        from numo9.purchases.approvals import approve as approve_order

        return approve_order(row, user)
    if kind == "expense_claim":
        from numo9.purchases import expense_claims

        return (
            expense_claims.approve(row, user) if approve else expense_claims.reject(row, user, note)
        )
    if kind == "pay_run":
        from numo9.payroll import approvals as payroll

        return payroll.approve(row, user) if approve else payroll.send_back(row, user, note)
    if kind == "tax_payment":
        from numo9.taxpayments.approvals import approve as approve_tax
        from numo9.taxpayments.cancel import cancel

        return approve_tax(row, user) if approve else cancel(row, user, note)
    # engagement: approving is signing the letter (O-05-T12); rejecting declines it — the
    # pending letter is withdrawn and the engagement goes back to proposed (only an Owner).
    from numo9.audit.service import record
    from numo9.practice.signature_flow import is_owner, withdraw

    if approve:
        raise Unsupported("engagement.sign")
    if not is_owner(user, organisation):
        raise PermissionError(kind)
    withdraw(row.engagement, user=user, reason=note)
    record(
        "portal.engagement.declined",
        obj=row,
        organisation=organisation,
        changes={"reason": [None, note]},
        actor=user,
    )
    return row
