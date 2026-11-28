"""The invoice email's "View invoice" link follows the revisions (D-03b-T23).

The link (``email.view_link``: ``/api/v1/invoice-view/<token>``) names one send of the invoice;
the PDF stored with that send is the revision that was current then. Once the invoice is revised
that PDF is superseded, so the link **always resolves to the current revision**:

- ``sent_revision(row)`` — the revision a send carried: the newest created before it;
- ``superseded(row)`` — a later revision replaced it: the link then redirects to the public
  invoice page (``public_page_url``, ``/i/<token>`` on the frontend), which says "This invoice
  was revised" and offers the current PDF;
- ``find_send(token)`` — the send of a valid token (no view recorded: the link itself records
  it, ``email.mark_viewed``); ``None`` for a bad token or a void invoice;
- ``public_invoice(row, token)`` — what the public page shows: the organisation, the number the
  link was for and the current number, totals and due date, whether it was revised and when,
  and the URL of the current PDF (``/api/v1/invoice-view/<token>/pdf``).
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core import signing

from .models import InvoiceEmail, InvoiceRevision, InvoiceStatus


def find_send(token: str) -> InvoiceEmail | None:
    from numo9.tenancy.context import org_context
    from numo9.tenancy.models import Organisation

    from .email import TOKEN_MAX_AGE, VIEW_SALT

    try:
        data = signing.loads(token, salt=VIEW_SALT, max_age=TOKEN_MAX_AGE)
    except signing.BadSignature:
        return None
    organisation = Organisation.objects.filter(public_id=data.get("o")).first()
    if organisation is None:
        return None
    with org_context(organisation):
        row: InvoiceEmail | None = (
            InvoiceEmail.objects.select_related(
                "organisation", "invoice", "invoice__contact", "invoice__current_revision"
            )
            .filter(public_id=data.get("e"))
            .first()
        )
    if row is None or row.invoice.status == InvoiceStatus.VOID:
        return None
    return row


def sent_revision(row: InvoiceEmail) -> InvoiceRevision | None:
    """The revision that was current when the email was sent."""
    found: InvoiceRevision | None = (
        InvoiceRevision._base_manager.filter(
            invoice_id=row.invoice_id, created_at__lte=row.created_at
        )
        .order_by("-revision")
        .first()
    )
    return found


def superseded(row: InvoiceEmail) -> bool:
    current = row.invoice.current_revision
    sent = sent_revision(row)
    return current is not None and sent is not None and current.pk != sent.pk


def public_page_url(token: str) -> str:
    return f"{settings.FRONTEND_URL}/i/{token}"


def public_invoice(row: InvoiceEmail, token: str) -> dict[str, Any]:
    from .invoices_api import _money
    from .revisions import issued_on

    invoice = row.invoice
    current = invoice.current_revision
    sent = sent_revision(row)
    revised = superseded(row)
    return {
        "organisation": row.organisation.name,
        "customer": invoice.contact.display_name,
        "number": (current.number_display if current else "") or invoice.number,
        "sent_number": (sent.number_display if sent else "") or invoice.number,
        "revised": revised,
        "revised_on": issued_on(current).isoformat() if revised and current else None,
        "revision": current.revision if current else 0,
        "date": invoice.date.isoformat(),
        "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
        "currency": invoice.currency,
        "total": _money(invoice.total),
        "amount_due": _money(invoice.total - invoice.amount_paid),
        "pdf": f"/api/v1/invoice-view/{token}/pdf",
    }
