"""The mobile Approvals tab (Y-02-T24…T27): what waits for approval, and why **this person** may
or may not approve each item — computed with the rules the approve endpoints apply, so the app
only shows them (the server stays the authority at approval time).

- ``bills`` — every bill **awaiting approval** (``purchases.bills.approve`` holders; the
  package's ``accounting.bills.approve``). Unlike the C-04 inbox, bills above the person's limit
  or routed to another role are **listed too**, with the reason they can't be approved (the
  Approvals tab shows a disabled Approve and says why — Phase 7 §3.5). Per bill: supplier,
  amount, due date, the person's A-03 limit, ``blocked`` — ``self`` (they wrote or submitted it,
  ``purchases.bill.self_approval``), ``not_routed`` (an E-02-T07 rule routes it to a role they
  don't hold), ``no_limit`` / ``limit`` (A-03 ``approval.no_limit`` / ``approval.limit_exceeded``)
  in the order ``bill_posting.approve`` checks them — the duplicate suspects (E-02-T03) and the
  PO match status (E-01/E-02-T08 match panel: ``none`` without PO lines, else the worst line's
  ``green`` / ``amber`` / ``red``).
- ``expense_claims`` — submitted claims (``purchases.expenses.approve``;
  ``accounting.expense_claims.approve``), with ``blocked`` ``self`` (the claimant, its writer or
  submitter — E-04 ``purchases.expense.self_approval``), ``no_limit`` / ``limit``.
- ``bill_approval(user, bill)`` — one bill's row (or ``None`` when it isn't awaiting approval or
  the person doesn't approve bills) and its **history** (the bill's audit events, newest first),
  for the bill detail screen.

Each section is ``{"state": "ok" | "gated" | "forbidden" | "error", "limit", "count",
"results"}`` (+ ``gated`` / ``forbidden`` / ``error`` like the home cards). Amounts are decimal
strings; lists are ordered by due date (none last), then submission, then id.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import structlog
from django.db import transaction
from django.db.models import F
from django.utils.translation import gettext as _

from numo9.catalogue.entitlements import get_resolver
from numo9.rbac.approvals import effective_limit
from numo9.rbac.models import ApprovalDocumentType
from numo9.rbac.resolver import has_perm
from numo9.tenancy.context import org_context

from .home import gate

log = structlog.get_logger("numo9.mobile_home")

#: Most rows per section (the oldest-due first); ``count`` is the full count.
ROW_LIMIT = 200
#: Most history events on a bill's detail.
HISTORY_LIMIT = 50

BILL_FEATURE, BILL_PERMISSION = "accounting.bills.approve", "purchases.bills.approve"
CLAIM_FEATURE, CLAIM_PERMISSION = (
    "accounting.expense_claims.approve",
    "purchases.expenses.approve",
)
MATCH_ORDER = ("green", "amber", "red")


def _money(value: Any) -> str | None:
    return None if value is None else f"{Decimal(value):.2f}"


def _person(user: Any) -> dict[str, str] | None:
    if user is None:
        return None
    return {"id": str(user.public_id), "name": user.name or user.email}


def _link(organisation: Any, kind: str, public_id: Any) -> str:
    return f"/org/{organisation.public_id}/{kind}/{public_id}"


def limit_blocked(limit: Decimal | None, amount: Decimal) -> str | None:
    """A-03: ``no_limit`` without a limit, ``limit`` above it — ``None`` within it."""
    if limit is None:
        return "no_limit"
    return "limit" if amount > limit else None


# ---- bills ---------------------------------------------------------------------------------------


def match_status(bill: Any) -> str:
    """The PO match panel's worst line status, ``none`` when no line bills a PO line."""
    from numo9.purchases.bill_from_po import match_panel

    if not bill.lines.filter(po_line__isnull=False).exists():
        return "none"
    statuses = [row["status"] for row in match_panel(bill)]
    known = [s for s in statuses if s in MATCH_ORDER]
    return max(known, key=MATCH_ORDER.index) if known else "none"


def bill_row(bill: Any, user: Any, limit: Decimal | None, today: dt.date) -> dict[str, Any]:
    from numo9.purchases.duplicates import suspects_for
    from numo9.purchases.routing import may_approve, route

    amount = Decimal(bill.total)
    authors = {bill.created_by_id, bill.submitted_by_id} - {None}
    mine = user.pk in authors
    routing = route(bill)
    blocked: str | None
    if mine:
        blocked = "self"
    elif not may_approve(bill, user, routing):
        blocked = "not_routed"
    else:
        blocked = limit_blocked(limit, amount)
    suspects = suspects_for(bill)
    organisation = bill.organisation
    return {
        "id": str(bill.public_id),
        "number": bill.number,
        "supplier": {"id": str(bill.contact.public_id), "name": bill.contact.display_name},
        "supplier_invoice_no": bill.supplier_invoice_no,
        "date": bill.date.isoformat(),
        "due_date": bill.due_date.isoformat() if bill.due_date else None,
        "overdue": bool(bill.due_date and bill.due_date < today),
        "amount": _money(amount),
        "currency": bill.currency or "CAD",
        "submitted_at": bill.submitted_at.isoformat() if bill.submitted_at else None,
        "submitted_by": _person(bill.submitted_by),
        "created_by": _person(bill.created_by),
        "mine": mine,
        "can_approve": blocked is None,
        "blocked": blocked,
        "limit": _money(limit),
        "routing": routing.explanation,
        "duplicates": len(suspects),
        "duplicate_message": suspects[0]["message"] if suspects else None,
        "match": match_status(bill),
        "purchase_order": None
        if bill.purchase_order is None
        else {"id": str(bill.purchase_order.public_id), "number": bill.purchase_order.number},
        "deep_link": _link(organisation, "bills", bill.public_id),
        "web_href": f"/o/{organisation.public_id}/purchases/bills/{bill.public_id}",
    }


def _bills_waiting() -> Any:
    from numo9.purchases.models import Bill, BillStatus

    return (
        Bill.objects.filter(status=BillStatus.AWAITING_APPROVAL, deleted_at__isnull=True)
        .select_related("contact", "created_by", "submitted_by", "purchase_order", "organisation")
        .order_by(F("due_date").asc(nulls_last=True), "submitted_at", "pk")
    )


def bills(user: Any, organisation: Any, today: dt.date) -> dict[str, Any]:
    limit = effective_limit(user, ApprovalDocumentType.BILL, organisation=organisation)
    waiting = _bills_waiting()
    return {
        "limit": _money(limit),
        "count": waiting.count(),
        "results": [bill_row(b, user, limit, today) for b in waiting[:ROW_LIMIT]],
    }


# ---- expense claims ------------------------------------------------------------------------------


def claim_row(claim: Any, user: Any, limit: Decimal | None) -> dict[str, Any]:
    amount = Decimal(claim.total)
    authors = {claim.claimant_id, claim.created_by_id, claim.submitted_by_id} - {None}
    mine = user.pk in authors
    blocked = "self" if mine else limit_blocked(limit, amount)
    organisation = claim.organisation
    return {
        "id": str(claim.public_id),
        "number": claim.number,
        "title": claim.title,
        "claimant": _person(claim.claimant),
        "amount": _money(amount),
        "currency": claim.currency or "CAD",
        "submitted_at": claim.submitted_at.isoformat() if claim.submitted_at else None,
        "receipts": claim.lines.filter(receipt__isnull=False).count(),
        "mine": mine,
        "can_approve": blocked is None,
        "blocked": blocked,
        "limit": _money(limit),
        "deep_link": _link(organisation, "expense-claims", claim.public_id),
        "web_href": f"/o/{organisation.public_id}/purchases/expense-claims/{claim.public_id}",
    }


def expense_claims(user: Any, organisation: Any, today: dt.date) -> dict[str, Any]:
    from numo9.purchases.models import ExpenseClaim, ExpenseClaimStatus

    limit = effective_limit(user, ApprovalDocumentType.EXPENSE_CLAIM, organisation=organisation)
    waiting = (
        ExpenseClaim.objects.filter(status=ExpenseClaimStatus.SUBMITTED, deleted_at__isnull=True)
        .select_related("claimant", "organisation")
        .order_by("submitted_at", "pk")
    )
    return {
        "limit": _money(limit),
        "count": waiting.count(),
        "results": [claim_row(c, user, limit) for c in waiting[:ROW_LIMIT]],
    }


# ---- envelope ------------------------------------------------------------------------------------

SECTIONS = {
    "bills": (BILL_FEATURE, BILL_PERMISSION, bills),
    "expense_claims": (CLAIM_FEATURE, CLAIM_PERMISSION, expense_claims),
}
NAMES: tuple[str, ...] = tuple(SECTIONS)


def _empty(state: str, **extra: Any) -> dict[str, Any]:
    return {"state": state, "limit": None, "count": 0, "results": [], **extra}


def section(name: str, user: Any, organisation: Any, today: dt.date) -> dict[str, Any]:
    feature, permission, build = SECTIONS[name]
    if not get_resolver().allows(organisation, feature):
        return _empty("gated", gated=gate(feature))
    if not has_perm(user, organisation, permission):
        return _empty(
            "forbidden",
            forbidden={
                "permission": permission,
                "detail": _("Your role doesn't include approving these."),
            },
        )
    try:
        with transaction.atomic():
            return {"state": "ok", **build(user, organisation, today)}
    except Exception:
        log.exception("mobile.approvals.section_failed", section=name)
        return _empty(
            "error",
            error={
                "code": "mobile.approvals.section_failed",
                "detail": _("This list couldn't be loaded. Try again."),
            },
        )


def approvals(
    user: Any, organisation: Any, today: dt.date, names: list[str] | None = None
) -> dict[str, Any]:
    """``{"as_of", "bills", "expense_claims"}`` (module docstring); ``names`` keeps some."""
    wanted = names or list(NAMES)
    with org_context(organisation):
        return {
            "as_of": today.isoformat(),
            **{name: section(name, user, organisation, today) for name in NAMES if name in wanted},
        }


# ---- one bill ------------------------------------------------------------------------------------


def history(bill: Any) -> list[dict[str, Any]]:
    """The bill's audit events, newest first: what was done, by whom, when (and why)."""
    from numo9.audit.models import AuditEvent
    from numo9.audit.presenter import action_label

    events = (
        AuditEvent.objects.filter(object_type="purchases.Bill", object_id=str(bill.public_id))
        .select_related("actor_user")
        .order_by("-created_at", "-id")[:HISTORY_LIMIT]
    )
    out = []
    for event in events:
        meta = event.meta or {}
        reason = meta.get("reason")
        out.append(
            {
                "id": str(event.public_id),
                "at": event.created_at.isoformat(),
                "action": event.action,
                "verb": event.action.rsplit(".", 1)[-1],
                "label": action_label(event.action),
                "actor": (event.actor_user.name or event.actor_user.email)
                if event.actor_user_id
                else "",
                "reason": str(reason) if reason else None,
            }
        )
    return out


def bill_approval(user: Any, organisation: Any, bill: Any, today: dt.date) -> dict[str, Any]:
    """``{"id", "approval", "history"}`` for the bill detail (module docstring)."""
    from numo9.purchases.models import BillStatus

    with org_context(organisation):
        approval: dict[str, Any] | None = None
        allowed = get_resolver().allows(organisation, BILL_FEATURE) and has_perm(
            user, organisation, BILL_PERMISSION
        )
        if allowed and bill.status == BillStatus.AWAITING_APPROVAL:
            limit = effective_limit(user, ApprovalDocumentType.BILL, organisation=organisation)
            approval = bill_row(bill, user, limit, today)
        return {"id": str(bill.public_id), "approval": approval, "history": history(bill)}
