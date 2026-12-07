"""The portal's invoices (O-05-T06): the organisation's invoices at their **current revision**,
the revisions they replaced, and each revision as it was issued.

- ``invoice_rows(organisation, user)`` — posted invoices (approved, sent, partly paid, paid, void),
  newest first: the number they are known by now (``number_display`` of the current revision,
  "101-1") with ``revision`` and ``revised``, the original number ("101"), the superseded
  revisions (number, when replaced), customer, dates, the current revision's total, what is still
  owed (``amount_due``), status, and ``can_share_link`` — the person may create a pay link (P-02:
  ``sales.invoices.send``, the online-payments feature, a connected gateway, something owed).
- ``revision_view(invoice, revision=None)`` — one revision **as issued** (its snapshot's PDF
  context: customer, lines, taxes, totals), ``current`` / ``superseded`` and the current number;
  a superseded revision is read-only (the screen draws the watermark) and names its successor.

Figures are the revisions' own (D-03b): a revised invoice shows once, at its current figures.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db.models import Prefetch, QuerySet
from django.utils.translation import gettext as _

from numo9.rbac.resolver import has_perm
from numo9.sales.models import POSTED_STATUSES, Invoice, InvoiceRevision, InvoiceStatus
from numo9.sales.revisions import restore

LIMIT = 200
ONLINE_WRITE = "accounting.online_payments.write"
SEND = "sales.invoices.send"


def _iso(value: Any) -> str | None:
    return value.isoformat() if value else None


def _money(value: Any) -> str | None:
    if value is None:
        return None
    return f"{Decimal(value):.2f}"


def posted_invoices() -> QuerySet[Invoice]:
    revisions = InvoiceRevision._base_manager.order_by("revision")
    return (
        Invoice.objects.filter(status__in=POSTED_STATUSES, deleted_at__isnull=True)
        .select_related("contact", "current_revision")
        .prefetch_related(Prefetch("revisions", queryset=revisions, to_attr="all_revisions"))
        .order_by("-date", "-pk")
    )


def may_share_link(organisation: Any, user: Any) -> bool:
    from numo9.catalogue.entitlements import get_resolver
    from numo9.payments.intents import payable_gateway

    return bool(
        getattr(user, "is_authenticated", False)
        and has_perm(user, organisation, SEND)
        and get_resolver().allows(organisation, ONLINE_WRITE)
        and payable_gateway(organisation) is not None
    )


def _current(invoice: Invoice) -> InvoiceRevision | None:
    found: InvoiceRevision | None = invoice.current_revision
    return found


def row(invoice: Invoice, *, share: bool) -> dict[str, Any]:
    current = _current(invoice)
    revisions: list[InvoiceRevision] = list(getattr(invoice, "all_revisions", []))
    number = (current.number_display if current else "") or invoice.number
    owed = Decimal(invoice.amount_due) if invoice.status != InvoiceStatus.VOID else Decimal(0)
    return {
        "id": str(invoice.public_id),
        "number": number,
        "original_number": invoice.number,
        "revision": current.revision if current else 0,
        "revised": bool(current and current.revision > 0),
        "superseded": [
            {
                "revision": r.revision,
                "number": r.number_display or invoice.number,
                "superseded_at": _iso(r.superseded_at),
            }
            for r in revisions
            if current is None or r.revision != current.revision
        ],
        "customer": invoice.contact.display_name,
        "date": _iso(invoice.date),
        "due_date": _iso(invoice.due_date),
        "total": _money(current.total if current else invoice.total),
        "amount_due": _money(owed),
        "currency": invoice.currency,
        "status": invoice.status,
        "status_label": str(InvoiceStatus(invoice.status).label),
        "can_share_link": share and owed > 0 and invoice.status != InvoiceStatus.VOID,
    }


def invoice_rows(organisation: Any, user: Any) -> list[dict[str, Any]]:
    share = may_share_link(organisation, user)
    return [row(invoice, share=share) for invoice in posted_invoices()[:LIMIT]]


def _lines(context: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "description": line.get("description", ""),
            "quantity": str(line.get("quantity", "")),
            "unit": _money(line.get("unit")),
            "tax_code": line.get("tax_code", ""),
            "amount": _money(line.get("amount")),
        }
        for line in context.get("lines", [])
    ]


def live_view(invoice: Invoice) -> dict[str, Any]:
    """An invoice without revisions yet (not posted): its figures now, as the only version."""
    from django.core.exceptions import ValidationError

    from numo9.sales.pdf import invoice_context

    try:
        context = invoice_context(invoice)
    except ValidationError:  # books not set up yet (no receivables account): the header only
        context = {}
    return {
        "id": str(invoice.public_id),
        "revision": 0,
        "number": invoice.number or str(_("Draft invoice")),
        "current": True,
        "superseded": False,
        "current_number": invoice.number or str(_("Draft invoice")),
        "replaced_by": None,
        "superseded_at": None,
        "reason": "",
        "issued_on": None,
        "customer": (context.get("customer") or {}).get("legal_name")
        or invoice.contact.display_name,
        "due_date": _iso(context.get("due_date")),
        "currency": context.get("currency") or invoice.currency,
        "lines": _lines(context),
        "subtotal": _money(context.get("subtotal")),
        "taxes": [
            {"name": t.get("name", ""), "amount": _money(t.get("amount"))}
            for t in context.get("taxes", [])
        ],
        "total": _money(context.get("total")),
        "tax_total": None,
        "revisions": [],
        "note": "",
    }


def revision_view(invoice: Invoice, revision: int | None = None) -> dict[str, Any] | None:
    """One revision as issued (module docstring); ``None`` when the revision doesn't exist."""
    current = _current(invoice)
    revisions = list(InvoiceRevision._base_manager.filter(invoice=invoice).order_by("revision"))
    wanted = current.revision if revision is None and current else revision
    shown = next((r for r in revisions if r.revision == wanted), None)
    if shown is None:
        return live_view(invoice) if not revisions and revision in (None, 0) else None
    snapshot = restore(shown.snapshot or {})
    context: dict[str, Any] = snapshot.get("pdf") or {}
    customer = context.get("customer") or {}
    is_current = current is not None and shown.pk == current.pk
    later = next((r for r in revisions if r.revision > shown.revision), None)
    return {
        "id": str(invoice.public_id),
        "revision": shown.revision,
        "number": shown.number_display or invoice.number,
        "current": is_current,
        "superseded": not is_current,
        "current_number": (current.number_display if current else "") or invoice.number,
        "replaced_by": (later.number_display or invoice.number)
        if later and not is_current
        else None,
        "superseded_at": _iso(shown.superseded_at),
        "reason": shown.reason,
        "issued_on": snapshot.get("issued_on"),
        "customer": customer.get("legal_name") or invoice.contact.display_name,
        "due_date": _iso(context.get("due_date")),
        "currency": context.get("currency") or invoice.currency,
        "lines": _lines(context),
        "subtotal": _money(context.get("subtotal")),
        "taxes": [
            {"name": t.get("name", ""), "amount": _money(t.get("amount"))}
            for t in context.get("taxes", [])
        ],
        "total": _money(shown.total),
        "tax_total": _money(shown.tax_total),
        "revisions": [
            {
                "revision": r.revision,
                "number": r.number_display or invoice.number,
                "current": current is not None and r.pk == current.pk,
            }
            for r in revisions
        ],
        "note": str(_("This version was replaced. It is kept read-only for your records."))
        if not is_current
        else "",
    }
