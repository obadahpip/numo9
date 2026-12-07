"""``PortalActionFeed`` — "What needs you" on the portal's home (O-05-T03).

``action_feed(organisation, user, today)`` asks every registered **source** for the items that wait
for this person in this organisation and returns them in **priority order**:

=====  ==================  ===============================================================
Prio   Source              Items
=====  ==================  ===============================================================
0      subscription        read-only organisation (view and export only) — fix the payment
5      subscription        payment failed, in the grace period — update the payment
10     signatures          engagement letters waiting for the organisation's signature (O-02
                           ``signature_flow.pending_signatures``; only an Owner signs)
20     tax_payments        tax payments awaiting approval (G-09 ``widget.portal_summary``)
25     approvals           the approvals inbox (C-04 ``rbac.inbox``: bills, purchase orders,
                           expense claims, journals, time) where the person may approve, plus
                           pay runs submitted (N-02) and sales invoices awaiting approval
                           (D-03a), each within the person's A-03 limit
30     document_requests   requests of the accountant with items still to send or to redo (O-03)
40     invoices            bills to pay — overdue or due within 7 days (one card, the total)
60     subscription        the trial ends within 7 days — choose a package
=====  ==================  ===============================================================

Inside a priority: overdue first, then by due date (none last), then title. Every item says what
the person can do (``action``: sign / approve / upload / pay / fix / choose), where (``href``, a
portal page) and whether **they** may (``can_act``; ``blocked`` says why not: ``owner_only``,
``limit``, ``self``); items the person may only follow stay listed (they still wait).

Each source runs only when the organisation's package has its feature and the person has its view
permission, so a portal user never sees a section they couldn't open. Figures come from the
services the full app uses (no separate math).

**Extension point:** ``register_source(FeedSource(...))`` — P-03 (portal service shop, another
branch) adds "service purchases waiting for payment" here without touching this module.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

#: Days ahead a bill counts as "due soon" and a trial as "ending soon".
SOON = 7


@dataclass
class FeedItem:
    kind: str
    id: str
    title: str
    subtitle: str
    action: str
    href: str
    priority: int
    amount: Decimal | None = None
    due_date: dt.date | None = None
    can_act: bool = True
    blocked: str | None = None
    source: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def overdue(self, today: dt.date) -> bool:
        return self.due_date is not None and self.due_date < today

    def as_dict(self, today: dt.date) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "source": self.source or self.kind,
            "id": self.id,
            "title": self.title,
            "subtitle": self.subtitle,
            "action": self.action,
            "href": self.href,
            "priority": self.priority,
            "amount": None if self.amount is None else f"{self.amount:.2f}",
            "due_date": self.due_date.isoformat() if self.due_date else None,
            "overdue": self.overdue(today),
            "can_act": self.can_act,
            "blocked": self.blocked,
            **self.extra,
        }


@dataclass(frozen=True)
class FeedContext:
    organisation: Organisation
    user: Any
    today: dt.date

    @property
    def portal(self) -> str:
        return f"/portal/{self.organisation.public_id}"

    def may(self, permission: str) -> bool:
        from numo9.rbac.resolver import has_perm

        return bool(
            getattr(self.user, "is_authenticated", False)
            and has_perm(self.user, self.organisation, permission)
        )

    def allows(self, feature: str | None) -> bool:
        if feature is None:
            return True
        from numo9.catalogue.entitlements import get_resolver

        return bool(get_resolver().allows(self.organisation, feature))


@dataclass(frozen=True)
class FeedSource:
    key: str
    items: Callable[[FeedContext], list[FeedItem]]
    #: Feature the organisation's package must include (``None``: always).
    feature: str | None = None
    #: Permission the person needs to see the source at all (``None``: every portal member).
    permission: str | None = None


_sources: dict[str, FeedSource] = {}


def register_source(source: FeedSource) -> FeedSource:
    _sources[source.key] = source
    return source


def sources() -> list[FeedSource]:
    return list(_sources.values())


def sort_key(item: FeedItem, today: dt.date) -> tuple[Any, ...]:
    return (
        item.priority,
        0 if item.overdue(today) else 1,
        item.due_date or dt.date.max,
        item.title,
        item.id,
    )


def action_feed(organisation: Organisation, user: Any, today: dt.date) -> dict[str, Any]:
    ctx = FeedContext(organisation, user, today)
    found: list[FeedItem] = []
    with org_context(organisation):
        for source in sources():
            if not ctx.allows(source.feature):
                continue
            if source.permission is not None and not ctx.may(source.permission):
                continue
            for item in source.items(ctx):
                item.source = item.source or source.key
                found.append(item)
    found.sort(key=lambda i: sort_key(i, today))
    rows = [item.as_dict(today) for item in found]
    return {
        "items": rows,
        "count": len(rows),
        "actionable": sum(1 for r in rows if r["can_act"]),
    }


# ---- sources ------------------------------------------------------------------------------------


def subscription_items(ctx: FeedContext) -> list[FeedItem]:
    from numo9.entitlements.presenter import entitlements_data

    state = entitlements_data(ctx.organisation)
    href = f"{ctx.portal}/account"
    if state["mode"] == "read_only":
        return [
            FeedItem(
                kind="subscription",
                id="read_only",
                title=_("Your organisation is read-only"),
                subtitle=_("You can still view and export everything. Pay to make changes again."),
                action="fix",
                href=href,
                priority=0,
            )
        ]
    if state["reason"] == "past_due":
        grace = state.get("grace_until")
        until = dt.datetime.fromisoformat(grace).date() if grace else None
        return [
            FeedItem(
                kind="subscription",
                id="past_due",
                title=_("Your Numo9 payment failed"),
                subtitle=_("Update the payment method before the grace period ends."),
                action="fix",
                href=href,
                priority=5,
                due_date=until,
            )
        ]
    left = state.get("trial_days_left")
    if state["reason"] == "trialing" and left is not None and left <= SOON:
        return [
            FeedItem(
                kind="subscription",
                id="trial",
                title=ngettext(
                    "Your trial ends in %(days)s day", "Your trial ends in %(days)s days", left
                )
                % {"days": left},
                subtitle=_("Choose a package to keep working without a break."),
                action="choose",
                href=href,
                priority=60,
                due_date=ctx.today + dt.timedelta(days=left),
            )
        ]
    return []


def signature_items(ctx: FeedContext) -> list[FeedItem]:
    from numo9.practice.signature_flow import is_owner, pending_signatures

    owner = is_owner(ctx.user, ctx.organisation)
    return [
        FeedItem(
            kind="signature",
            id=str(letter.public_id),
            title=_("Sign the engagement letter: %(title)s") % {"title": letter.engagement.title},
            subtitle=_("%(practice)s · version %(version)s")
            % {"practice": letter.engagement.practice.name, "version": letter.version},
            action="sign",
            href=f"{ctx.portal}/documents/sign/{letter.public_id}",
            priority=10,
            can_act=owner,
            blocked=None if owner else "owner_only",
        )
        for letter in pending_signatures(ctx.organisation).order_by("sent_at", "pk")
    ]


def tax_payment_items(ctx: FeedContext) -> list[FeedItem]:
    from numo9.taxpayments.widget import portal_summary

    summary = portal_summary(ctx.organisation, ctx.user, ctx.today)
    return [
        FeedItem(
            kind="approval",
            source="tax_payments",
            id=row["id"],
            title=_("Approve the tax payment: %(label)s") % {"label": row["label"]},
            subtitle=_("Started by %(person)s") % {"person": row["initiated_by"] or "—"},
            action="approve",
            href=f"{ctx.portal}/approvals?kind=tax_payment",
            priority=20,
            amount=Decimal(row["amount"]),
            due_date=dt.date.fromisoformat(row["due_date"]),
            can_act=row["can_approve"],
            blocked=None if row["can_approve"] else "self_or_permission",
            extra={"approval_kind": "tax_payment"},
        )
        for row in summary["awaiting_approval"]
    ]


def approval_items(ctx: FeedContext) -> list[FeedItem]:
    """What the person may approve (``approvals.pending``), one card each."""
    from .approvals import pending

    return [
        FeedItem(
            kind="approval",
            source=row["kind"],
            id=row["id"],
            title=row["title"],
            subtitle=row["subtitle"],
            action="approve",
            href=f"{ctx.portal}/approvals?kind={row['kind']}",
            priority=25,
            amount=Decimal(row["amount"]),
            due_date=dt.date.fromisoformat(row["date"]) if row.get("date") else None,
            can_act=row["can_approve"],
            blocked=row["blocked"],
            extra={"approval_kind": row["kind"]},
        )
        for row in pending(ctx.user, ctx.organisation)
        if row["blocked"] != "self"  # their own submissions wait for someone else
    ]


def document_request_items(ctx: FeedContext) -> list[FeedItem]:
    from numo9.practice.docrequests import items_of, progress
    from numo9.practice.models import DocumentRequest, DocumentRequestStatus

    rows = (
        DocumentRequest._base_manager.filter(
            organisation=ctx.organisation,
            status=DocumentRequestStatus.SENT,
            deleted_at__isnull=True,
        )
        .select_related("practice")
        .order_by("due_date", "sent_at", "pk")
    )
    found: list[FeedItem] = []
    may_upload = ctx.may("documents.file.upload")
    for request in rows:
        counts = progress(request, items_of(request))
        left = counts["pending"] + counts["rejected"]
        if not left:
            continue  # everything sent: the accountant's turn
        found.append(
            FeedItem(
                kind="document_request",
                id=str(request.public_id),
                title=_("Send documents: %(title)s") % {"title": request.title},
                subtitle=_("%(practice)s · %(done)s of %(total)s done")
                % {
                    "practice": request.practice.name,
                    "done": counts["done"],
                    "total": counts["total"],
                },
                action="upload",
                href=f"{ctx.portal}/documents/requests/{request.public_id}",
                priority=30,
                due_date=request.due_date,
                can_act=may_upload,
                blocked=None if may_upload else "permission",
                extra={"left": left, "percent": counts["percent"]},
            )
        )
    return found


def bills_due_items(ctx: FeedContext) -> list[FeedItem]:
    from numo9.purchases.models import Bill, BillStatus

    horizon = ctx.today + dt.timedelta(days=SOON)
    bills = list(
        Bill.objects.filter(
            status__in=(BillStatus.AWAITING_PAYMENT, BillStatus.PARTIALLY_PAID),
            deleted_at__isnull=True,
            due_date__lte=horizon,
        ).order_by("due_date", "pk")
    )
    if not bills:
        return []
    total = sum((Decimal(b.amount_due) for b in bills), Decimal("0"))
    overdue = sum(1 for b in bills if b.due_date and b.due_date < ctx.today)
    first = min(b.due_date for b in bills if b.due_date)
    return [
        FeedItem(
            kind="invoices",
            source="bills_due",
            id="bills_due",
            title=ngettext("%(count)s bill to pay", "%(count)s bills to pay", len(bills))
            % {"count": len(bills)},
            subtitle=_("%(overdue)s overdue · the rest due within 7 days") % {"overdue": overdue},
            action="pay",
            href=f"/o/{ctx.organisation.public_id}/purchases/bills?tab=awaiting_payment",
            priority=40,
            amount=total,
            due_date=first,
            can_act=ctx.may("purchases.bills.write"),
            blocked=None if ctx.may("purchases.bills.write") else "permission",
            extra={"count": len(bills), "overdue_count": overdue},
        )
    ]


def register_sources() -> None:
    register_source(
        FeedSource("subscription", subscription_items, permission="organisation.billing.view")
    )
    register_source(FeedSource("signatures", signature_items, feature="portal.requests.read"))
    register_source(
        FeedSource(
            "tax_payments",
            tax_payment_items,
            feature="tax.payments.read",
            permission="tax.payments.view",
        )
    )
    register_source(FeedSource("approvals", approval_items))
    register_source(
        FeedSource(
            "document_requests",
            document_request_items,
            feature="portal.requests.read",
            permission="documents.file.view",
        )
    )
    register_source(
        FeedSource(
            "bills_due",
            bills_due_items,
            feature="accounting.bills.read",
            permission="purchases.bills.view",
        )
    )
