"""Dispute evidence (P-05-T06): the pack built from Numo9's records, submitted to Stripe once.

``checklist(dispute)`` — what the pack holds, each item ``available`` or not (the dispute screen's
evidence checklist, P-05-T08):

- ``invoice`` — the invoice PDF as it stands, **current revision** (``render_invoice_pdf``);
- ``revisions`` — the revision history (number, date, total, reason of each revision) as text;
- ``receipt`` — the receipt PDF of the payment (P-02-T10), when issued;
- ``emails`` — the log of emails sent to the customer about the invoice (A-07 outbox: date,
  recipient, subject) as text;
- ``engagement`` — for a service bought in the portal (P-03), the signed engagement letter PDF
  (O-02-T06) — not applicable otherwise;
- ``files`` — files the user added (``add_file``: PDF / PNG / JPG, ≤ 5 MB).

``submit(dispute, user)`` — only while the dispute needs a response (``payments.dispute.closed`` /
``.not_open``, 409) and only once (``payments.dispute.already_submitted``, 409): uploads the files
to the connected account (``purpose=dispute_evidence``) and sets the Stripe evidence — ``receipt``
(receipt PDF), ``service_documentation`` (the signed letter, else the invoice PDF),
``uncategorized_file`` (the invoice PDF when the letter took ``service_documentation``, else the
first added file), ``uncategorized_text`` (revision history + emails log + the user's note),
``customer_name``, ``customer_email_address``, ``product_description`` — with ``submit=true``.
The pack (items, Stripe file ids) is kept in ``evidence``; ``evidence_submitted_at`` set; audited
``payments.dispute.evidence_submitted``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from numo9.i18n.errors import CatalogueError, define
from numo9.tenancy.context import org_context

from .gateway import gateway_for
from .models import NEEDS_RESPONSE, PaymentDispute

MAX_FILE = 5 * 1024 * 1024
TEXT_MAX = 20000
FILE_TYPES = (".pdf", ".png", ".jpg", ".jpeg")

NOT_OPEN = define(
    "payments.dispute.not_open",
    gettext_lazy("This dispute doesn't take evidence any more (it is %(status)s)."),
    409,
)
ALREADY_SUBMITTED = define(
    "payments.dispute.already_submitted",
    gettext_lazy("The evidence was already submitted on %(date)s. Stripe accepts it once."),
    409,
)
FILE_REFUSED = define(
    "payments.dispute.file_refused",
    gettext_lazy("Add a PDF, PNG or JPG file of 5 MB or less."),
)


@dataclass
class Item:
    key: str
    label: str
    available: bool
    detail: str = ""
    filename: str = ""
    content: bytes = b""
    text: str = ""


@dataclass
class Pack:
    items: list[Item] = field(default_factory=list)

    def get(self, key: str) -> Item | None:
        return next((item for item in self.items if item.key == key), None)

    def summary(self) -> list[dict[str, Any]]:
        return [
            {"key": i.key, "label": i.label, "available": i.available, "detail": i.detail}
            for i in self.items
        ]


def _invoice_pdf(payment: Any) -> Item:
    from numo9.sales.current import current_number
    from numo9.sales.pdf import render_invoice_pdf

    invoice = payment.invoice
    number = current_number(invoice)
    return Item(
        "invoice",
        _("Invoice PDF — current revision %(number)s") % {"number": number},
        True,
        filename=f"invoice-{number}.pdf",
        content=render_invoice_pdf(invoice),
    )


def _revisions(payment: Any) -> Item:
    from numo9.sales.models import InvoiceRevision

    rows = InvoiceRevision.objects.filter(invoice=payment.invoice).order_by("revision")
    lines = [
        f"{r.number_display or r.revision} ({r.created_at.date().isoformat()}): total {r.total}"
        f" — {r.reason or _('first issue')}"
        for r in rows
    ]
    return Item(
        "revisions",
        _("Revision history (%(count)d)") % {"count": len(lines)},
        bool(lines),
        text="\n".join(lines),
    )


def _read(document: Any) -> bytes:
    from numo9.files.storage import open_object

    data: bytes = open_object(document.file_key).read()
    return data


def _receipt(payment: Any) -> Item:
    document = payment.receipt_document
    if document is None:
        return Item("receipt", _("Receipt"), False, detail=_("No receipt was issued"))
    return Item(
        "receipt",
        _("Receipt %(number)s") % {"number": payment.receipt_number},
        True,
        filename=f"receipt-{payment.receipt_number or payment.public_id}.pdf",
        content=_read(document),
    )


def _emails(payment: Any) -> Item:
    from numo9.notifications.models import EmailMessage

    rows = EmailMessage.objects.filter(metadata__invoice=str(payment.invoice.public_id)).order_by(
        "created_at"
    )
    lines = [f"{m.created_at.date().isoformat()} → {m.to_email}: {m.subject}" for m in rows]
    return Item(
        "emails",
        _("Emails sent to the customer (%(count)d)") % {"count": len(lines)},
        bool(lines),
        text="\n".join(lines),
    )


def _engagement(payment: Any) -> Item:
    from numo9.practice.models import EngagementLetter

    purchase = getattr(payment, "service_purchase", None)
    label = _("Signed engagement letter")
    if purchase is None or purchase.engagement_id is None:
        return Item("engagement", label, False, detail=_("Not a service bought in the portal"))
    letter = (
        EngagementLetter._base_manager.filter(engagement_id=purchase.engagement_id, status="signed")
        .order_by("-version")
        .first()
    )
    if letter is None or letter.document_id is None:
        return Item("engagement", label, False, detail=_("No signed letter"))
    with org_context(purchase.organisation):
        content = _read(letter.document)
    return Item(
        "engagement",
        label,
        True,
        filename=f"engagement-letter-v{letter.version}.pdf",
        content=content,
    )


def build(dispute: PaymentDispute) -> Pack:
    """The pack from the records (module docstring); call in the organisation's context."""
    payment = dispute.payment
    pack = Pack([_invoice_pdf(payment), _revisions(payment), _receipt(payment), _emails(payment)])
    pack.items.append(_engagement(payment))
    added = (dispute.evidence or {}).get("added") or []
    pack.items.append(
        Item(
            "files",
            _("Files you added (%(count)d)") % {"count": len(added)},
            bool(added),
        )
    )
    return pack


def checklist(dispute: PaymentDispute) -> list[dict[str, Any]]:
    with org_context(dispute.organisation):
        return build(dispute).summary()


def _check_open(row: PaymentDispute) -> None:
    if row.evidence_submitted_at is not None:
        raise CatalogueError(ALREADY_SUBMITTED, date=row.evidence_submitted_at.date().isoformat())
    if row.status not in NEEDS_RESPONSE:
        raise CatalogueError(NOT_OPEN, status=str(row.get_status_display()).lower())


def add_file(
    dispute: PaymentDispute, name: str, content: bytes, user: Any = None
) -> dict[str, Any]:
    """Add a file of the user's to the pack (uploaded to Stripe at once, kept by id)."""
    with org_context(dispute.organisation), transaction.atomic():
        row = PaymentDispute.objects.select_for_update().get(pk=dispute.pk)
        _check_open(row)
        if not name.lower().endswith(FILE_TYPES) or not content or len(content) > MAX_FILE:
            raise CatalogueError(FILE_REFUSED)
        gateway = row.payment.gateway
        made = gateway_for(gateway).upload_file(
            gateway.stripe_account_id, filename=name[:100], content=content
        )
        evidence = dict(row.evidence or {})
        added = list(evidence.get("added") or [])
        added.append({"name": name[:100], "file": str(made.get("id") or ""), "size": len(content)})
        evidence["added"] = added
        row.evidence = evidence
        row.save(update_fields=["evidence", "updated_at"])
        last: dict[str, Any] = added[-1]
        return last


def submit(dispute: PaymentDispute, user: Any = None, note: str = "") -> PaymentDispute:
    """Upload the pack and submit it to Stripe, once (module docstring)."""
    from numo9.audit.service import record

    with org_context(dispute.organisation), transaction.atomic():
        row: PaymentDispute = (
            PaymentDispute.objects.select_for_update(of=("self",))
            .select_related("payment", "payment__gateway", "payment__invoice")
            .get(pk=dispute.pk)
        )
        _check_open(row)
        payment = row.payment
        gateway = payment.gateway
        stripe = gateway_for(gateway)
        pack = build(row)
        uploaded: dict[str, str] = {}
        for item in pack.items:
            if item.available and item.content:
                made = stripe.upload_file(
                    gateway.stripe_account_id, filename=item.filename, content=item.content
                )
                uploaded[item.key] = str(made.get("id") or "")
        added = [a["file"] for a in (row.evidence or {}).get("added") or [] if a.get("file")]
        evidence: dict[str, Any] = {}
        if "receipt" in uploaded:
            evidence["receipt"] = uploaded["receipt"]
        if "engagement" in uploaded:
            evidence["service_documentation"] = uploaded["engagement"]
            evidence["uncategorized_file"] = uploaded.get("invoice", "")
        else:
            evidence["service_documentation"] = uploaded.get("invoice", "")
            if added:
                evidence["uncategorized_file"] = added[0]
        texts = [
            (item.label + ":\n" + item.text)
            for item in pack.items
            if item.key in ("revisions", "emails") and item.available
        ]
        if note.strip():
            texts.append(note.strip())
        if texts:
            evidence["uncategorized_text"] = "\n\n".join(texts)[:TEXT_MAX]
        contact = payment.invoice.contact
        evidence["customer_name"] = contact.display_name[:200]
        email = str(getattr(contact, "email", "") or "")
        if email:
            evidence["customer_email_address"] = email
        evidence["product_description"] = (
            _("Invoice %(number)s") % {"number": payment.invoice.number}
        )[:200]
        evidence = {k: v for k, v in evidence.items() if v}
        stripe.update_dispute(
            gateway.stripe_account_id, row.stripe_dispute_id, evidence=evidence, submit=True
        )
        stored = dict(row.evidence or {})
        stored.update(
            {"items": pack.summary(), "files": uploaded, "fields": sorted(evidence), "note": note}
        )
        row.evidence = stored
        row.evidence_submitted_at = timezone.now()
        row.save(update_fields=["evidence", "evidence_submitted_at", "updated_at"])
        record(
            "payments.dispute.evidence_submitted",
            obj=row,
            meta={"dispute": row.stripe_dispute_id, "fields": sorted(evidence)},
            actor=user,
        )
        return row
