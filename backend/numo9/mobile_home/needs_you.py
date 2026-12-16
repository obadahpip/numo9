"""The mobile Needs-you list (Y-02-T04): what **this person** may act on now, in one ordered list.

Every source reads the service the web screen uses — never separate rules:

- ``bill_approval`` — bills awaiting approval that the C-04 approvals inbox says this person may
  approve (``purchases.approvables.bill_items``: routed to a role they hold, within their A-03
  bill approval limit, never a bill they wrote or submitted);
- ``expense_claim_approval`` — submitted expense claims within their expense-claim limit, never
  their own (``purchases.approvables.expense_claim_items``, E-04: submitter ≠ approver);
- ``tax_due`` — tax amounts owing that can be paid (no payment in flight) due within
  ``TAX_DAYS`` days or overdue (``taxpayments.widget.taxes_due``: the Owing tab's rules) — for
  people who may pay taxes (``tax.payments.initiate``);
- ``invoice_revised`` — invoices whose **current** revision (101-1, 101-2…) was saved by someone
  else (the accountant) in the last ``REVISED_DAYS`` days — for people who send invoices, so they
  can review and resend it (D-03b revisions);
- ``capture_review`` — receipts and bills read by E-05 that wait for review with a **low**
  confidence field (lowest confidence below the Medium band, or a field not found) — for people
  who confirm captures.

A source whose feature the package lacks, or whose permission the person lacks, adds nothing
and is reported in ``sources`` (``gated`` / ``forbidden``); one failing source is reported as
``error`` and never breaks the others.

**Order** (deterministic): source priority (tax due, bills, expense claims, revised invoices,
captures), then due date (oldest first; none last), then the item's id.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import structlog
from django.db import transaction
from django.utils import timezone

from numo9.catalogue.entitlements import get_resolver
from numo9.rbac.resolver import has_perm
from numo9.tenancy.context import org_context

log = structlog.get_logger("numo9.mobile_home")

TAX_DAYS = 7
REVISED_DAYS = 7
CAPTURE_LIMIT = 50

BILL, CLAIM, TAX, REVISED, CAPTURE = (
    "bill_approval",
    "expense_claim_approval",
    "tax_due",
    "invoice_revised",
    "capture_review",
)
TYPES: tuple[str, ...] = (TAX, BILL, CLAIM, REVISED, CAPTURE)  # priority order


def _money(value: Any) -> str | None:
    return None if value is None else f"{Decimal(value):.2f}"


def _link(organisation: Any, kind: str, public_id: Any) -> str:
    """The app's deep link (``/org/<org>/<kind>/<id>``)."""
    return f"/org/{organisation.public_id}/{kind}/{public_id}"


def _row(
    organisation: Any,
    *,
    type: str,
    id: str,
    title: str,
    subtitle: str,
    amount: Any,
    currency: str,
    due_date: dt.date | None,
    today: dt.date,
    link: str,
    web_href: str,
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "type": type,
        "priority": TYPES.index(type) + 1,
        "id": id,
        "title": title,
        "subtitle": subtitle,
        "amount": _money(amount),
        "currency": currency or "CAD",
        "due_date": due_date.isoformat() if due_date else None,
        "overdue": bool(due_date and due_date < today),
        "deep_link": link,
        "web_href": web_href,
        "meta": meta or {},
    }


# ---- sources -------------------------------------------------------------------------------------


def bills(user: Any, organisation: Any, today: dt.date) -> list[dict[str, Any]]:
    from numo9.purchases.approvables import bill_items
    from numo9.purchases.models import Bill

    found = [i for i in bill_items(user, organisation, True) if i["can_approve"]]
    details = {
        str(b["public_id"]): b
        for b in Bill.objects.filter(public_id__in=[i["id"] for i in found]).values(
            "public_id", "due_date", "currency", "supplier_invoice_no"
        )
    }
    out = []
    for i in found:
        bill = details.get(i["id"], {})
        out.append(
            _row(
                organisation,
                type=BILL,
                id=i["id"],
                title=i["title"],
                subtitle=i["subtitle"],
                amount=i["amount"],
                currency=bill.get("currency", "CAD"),
                due_date=bill.get("due_date"),
                today=today,
                link=_link(organisation, "bills", i["id"]),
                web_href=i["url"],
                meta={
                    "supplier_invoice_no": bill.get("supplier_invoice_no", ""),
                    "limit": i["limit"],
                    "date": i["date"],
                    "submitted_by": i["submitted_by"],
                },
            )
        )
    return out


def expense_claims(user: Any, organisation: Any, today: dt.date) -> list[dict[str, Any]]:
    from numo9.purchases.approvables import expense_claim_items

    return [
        _row(
            organisation,
            type=CLAIM,
            id=i["id"],
            title=i["title"],
            subtitle=i["subtitle"],
            amount=i["amount"],
            currency="CAD",
            due_date=None,
            today=today,
            link=_link(organisation, "expense-claims", i["id"]),
            web_href=i["url"],
            meta={"limit": i["limit"], "submitted_at": i["submitted_at"]},
        )
        for i in expense_claim_items(user, organisation, True)
        if i["can_approve"]
    ]


def taxes(user: Any, organisation: Any, today: dt.date) -> list[dict[str, Any]]:
    from numo9.taxpayments.widget import taxes_due

    horizon = today + dt.timedelta(days=TAX_DAYS)
    body = taxes_due(organisation, user, today, shown=None)
    out = []
    for i in body["items"]:
        due = dt.date.fromisoformat(i["due_date"])
        if due > horizon:
            continue
        out.append(
            _row(
                organisation,
                type=TAX,
                id=i["id"],
                title=i["label"],
                subtitle=i["kind"],
                amount=i["balance"],
                currency="CAD",
                due_date=due,
                today=today,
                link=_link(organisation, "tax-payments", i["id"]),
                web_href=i["href"],
                meta={"kind": i["kind"], "days_left": (due - today).days},
            )
        )
    return out


def revised_invoices(user: Any, organisation: Any, today: dt.date) -> list[dict[str, Any]]:
    from numo9.sales.models import InvoiceRevision

    since = timezone.now() - dt.timedelta(days=REVISED_DAYS)
    rows = (
        InvoiceRevision.objects.filter(
            revision__gte=1,
            superseded_at__isnull=True,
            created_at__gte=since,
            deleted_at__isnull=True,
            invoice__deleted_at__isnull=True,
        )
        .exclude(created_by=user)
        .select_related("invoice", "invoice__contact", "created_by")
    )
    out = []
    for rev in rows:
        invoice = rev.invoice
        out.append(
            _row(
                organisation,
                type=REVISED,
                id=str(invoice.public_id),
                title=invoice.contact.display_name,
                subtitle=rev.number_display or invoice.number,
                amount=rev.total,
                currency=invoice.currency,
                due_date=invoice.due_date,
                today=today,
                link=_link(organisation, "invoices", invoice.public_id),
                web_href=f"/o/{organisation.public_id}/sales/invoices/{invoice.public_id}",
                meta={
                    "number": rev.number_display,
                    "revision": rev.revision,
                    "reason": rev.reason,
                    "revised_at": rev.created_at.isoformat(),
                    "revised_by": rev.created_by.name if rev.created_by else "",
                    "status": invoice.status,
                },
            )
        )
    return out


def captures(user: Any, organisation: Any, today: dt.date) -> list[dict[str, Any]]:
    from django.db.models import Q

    from numo9.capture.api import live_items, tab_filter
    from numo9.capture.models import MEDIUM

    low = Q(min_confidence__isnull=True) | Q(min_confidence__lt=MEDIUM)
    rows = (
        live_items()
        .filter(tab_filter("review"))
        .filter(low)
        .prefetch_related("fields")
        .order_by("created_at", "pk")[:CAPTURE_LIMIT]
    )
    out = []
    for job in rows:
        fields = {f.name: f.value for f in job.fields.all()}
        supplier = job.supplier.display_name if job.supplier else fields.get("supplier_name", "")
        out.append(
            _row(
                organisation,
                type=CAPTURE,
                id=str(job.public_id),
                title=supplier or job.document.name,
                subtitle=job.document.name,
                amount=_safe_amount(fields.get("total")),
                currency=job.currency or "CAD",
                due_date=None,
                today=today,
                link=_link(organisation, "capture", job.public_id),
                web_href=f"/o/{organisation.public_id}/capture?item={job.public_id}",
                meta={
                    "confidence": job.band,
                    "min_confidence": (
                        None if job.min_confidence is None else f"{job.min_confidence:.3f}"
                    ),
                    "document_date": job.document_date.isoformat() if job.document_date else None,
                },
            )
        )
    return out


def _safe_amount(value: Any) -> Decimal | None:
    try:
        return Decimal(str(value)) if value not in (None, "") else None
    except ArithmeticError:
        return None


# ---- registry ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Source:
    type: str
    feature: str
    permission: str
    items: Callable[[Any, Any, dt.date], list[dict[str, Any]]]


SOURCES: tuple[Source, ...] = (
    Source(TAX, "tax.payments.read", "tax.payments.initiate", taxes),
    Source(BILL, "accounting.bills.approve", "purchases.bills.approve", bills),
    Source(
        CLAIM, "accounting.expense_claims.approve", "purchases.expenses.approve", expense_claims
    ),
    Source(REVISED, "accounting.sales_invoices.write", "sales.invoices.send", revised_invoices),
    Source(CAPTURE, "accounting.documents.write", "documents.capture.confirm", captures),
)


def _sort_key(item: dict[str, Any]) -> tuple[int, str, str]:
    return (item["priority"], item["due_date"] or "9999-12-31", item["id"])


def needs_you(user: Any, organisation: Any, today: dt.date) -> dict[str, Any]:
    """``{"as_of", "count", "counts", "sources", "results"}`` (module docstring)."""
    resolver = get_resolver()
    results: list[dict[str, Any]] = []
    sources: dict[str, str] = {}
    counts: dict[str, int] = {}
    with org_context(organisation):
        for source in SOURCES:
            counts[source.type] = 0
            if not resolver.allows(organisation, source.feature):
                sources[source.type] = "gated"
                continue
            if not has_perm(user, organisation, source.permission):
                sources[source.type] = "forbidden"
                continue
            try:
                with transaction.atomic():
                    found = source.items(user, organisation, today)
            except Exception:
                log.exception("mobile.needs_you.source_failed", source=source.type)
                sources[source.type] = "error"
                continue
            sources[source.type] = "ok"
            counts[source.type] = len(found)
            results.extend(found)
    results.sort(key=_sort_key)
    return {
        "as_of": today.isoformat(),
        "count": len(results),
        "counts": counts,
        "sources": sources,
        "results": results,
    }
