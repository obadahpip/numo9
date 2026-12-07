"""Invoice PDF (D-03a-T09) on the one document template system (A-10-T16, gap-43): Letter, 1 in
margins, the brand header with the issuer's legal name, address and GST/HST program account.

The invoice adds: the organisation's **branding theme** (its accent colour from its email
branding, A-07-T04 — black when none; logos are drawn only from ``data:`` URIs, the renderer
fetches nothing), the customer and billing address, number (``Draft`` before approval), dates and
terms, the lines (quantity, unit price, discount, tax code, amount), **tax per component** (GST,
HST, PST, QST — never one lumped "Tax"), the totals and amount due, the **QST number** when the
organisation is registered in Quebec, notes and terms, and a **pay-advice** slip to tear off and
send back with a cheque. The language is the one frozen when the invoice was issued
(``numo9.documents.issued``, X-02-T24) — for a draft, the customer's document language now.

``invoice_context(invoice)`` builds the data; ``sample_invoice_context()`` is the Canadian sample
the theme preview uses (Refined Interiors Inc., Toronto, billing Maple Leaf Supply Ltd., HST 13 %);
``render_invoice_pdf(invoice)`` → PDF bytes.

Credit notes (D-06-T07) use the same baseline and parts (``sales/credit_note.html``): a red
"Credit note" title, the number (``Draft`` before approval), the date and the invoice it credits,
the lines and tax per component, the total credit, what has been applied or refunded and the
credit remaining — no pay-advice slip (nothing is owed). ``credit_note_context(note)``,
``render_credit_note_pdf(note)``.
"""

from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal
from typing import Any

from django.utils import translation
from django.utils.translation import gettext as _

from numo9.documents.pdf import render_pdf
from numo9.documents.sample_data import sample_context
from numo9.tenancy.context import org_context

from .models import CreditNote, Invoice

TEMPLATE = "sales/invoice.html"
CREDIT_NOTE_TEMPLATE = "sales/credit_note.html"
DEFAULT_ACCENT = "#111111"
COLOUR = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _registration(organisation: Any, kind: str, day: dt.date) -> str:
    from numo9.orgsettings.models import RegistrationStatus, TaxRegistration
    from numo9.orgsettings.validators import display_registration_number

    found = (
        TaxRegistration.objects.filter(organisation=organisation, type=kind)
        .exclude(status=RegistrationStatus.CLOSED)
        .order_by("-effective_from")
    )
    for row in found:
        if (row.effective_from is None or row.effective_from <= day) and (
            row.effective_to is None or row.effective_to >= day
        ):
            return display_registration_number(kind, row.number)
    return ""


def _accent(organisation: Any) -> str:
    from numo9.notifications.models import OrganisationBranding

    branding = OrganisationBranding._base_manager.filter(organisation=organisation).first()
    colour = getattr(branding, "colour", "") or ""
    return colour if COLOUR.match(colour) else DEFAULT_ACCENT


def _issuer(organisation: Any, day: dt.date) -> dict[str, Any]:
    from numo9.orgsettings.service import get_settings

    settings = get_settings(organisation)
    prefix = "mailing" if settings.mailing_line1 else "physical"
    return {
        "legal_name": settings.legal_name or settings.display_name or organisation.name,
        "address_line": " ".join(
            x
            for x in (getattr(settings, f"{prefix}_line1"), getattr(settings, f"{prefix}_line2"))
            if x
        ),
        "city": getattr(settings, f"{prefix}_city"),
        "province": getattr(settings, f"{prefix}_province"),
        "postal_code": getattr(settings, f"{prefix}_postal_code"),
        "business_number": _registration(organisation, "rt", day),
        "qst_number": _registration(organisation, "qst", day),
        "phone": settings.phone,
        "email": settings.email,
    }


def _customer(invoice: Any) -> dict[str, Any]:
    from numo9.contacts.models import AddressKind

    contact = invoice.contact
    address = (
        contact.addresses.filter(kind=AddressKind.BILLING, deleted_at__isnull=True).first()
        if hasattr(contact, "addresses")
        else None
    )
    return {
        "legal_name": contact.legal_name or contact.display_name,
        "address_line": " ".join(x for x in (address.line1, address.line2) if x) if address else "",
        "city": address.city if address else "",
        "province": address.province if address else "",
        "postal_code": address.postal_code if address else "",
    }


def _body(document: Any, result: Any) -> dict[str, Any]:
    """The lines, tax per component and totals both templates print."""
    lines = list(document.lines.select_related("tax_code").order_by("position", "pk"))
    names = {}
    for line in lines:
        if line.tax_code is not None:
            for link in line.tax_code.components.select_related("component"):
                names[link.component.key] = link.component.name
    return {
        "accent": _accent(document.organisation),
        "issuer": _issuer(document.organisation, document.date),
        "customer": _customer(document),
        "document_number": document.number or _("Draft"),
        "draft": not document.number,
        "issue_date": document.date,
        "reference": document.reference,
        "tax_included": result.tax_included,
        "lines": [
            {
                "description": line.description,
                "quantity": f"{line.quantity.normalize():f}",
                "unit": line.unit_price,
                "discount_percent": (
                    f"{line.discount_value.normalize():f} %"
                    if line.discount_type == "percent" and line.discount_value
                    else ""
                ),
                "discount_amount": (
                    line.discount_value
                    if line.discount_type == "amount" and line.discount_value
                    else None
                ),
                "tax_code": line.tax_code.name if line.tax_code else "",
                "tax_code_id": line.tax_code_id,  # X-02-T28: relabelled in another language
                "amount": figures.net,
            }
            for line, figures in zip(lines, result.lines, strict=True)
        ],
        "subtotal": result.subtotal,
        "discount_total": result.discount_total,
        "taxes": [
            {"key": key, "name": names.get(key, key.upper()), "amount": amount}
            for key, amount in result.tax_by_component.items()
            if amount
        ],
        "total": result.total,
        "currency": document.currency,
        # R-02-T09: foreign amounts print with their code; the option prints it on every document
        **_currency_display(document.organisation),
        "notes": document.notes,
    }


def _currency_display(organisation: Any) -> dict[str, Any]:
    from numo9.currencies.rates import base_currency
    from numo9.orgsettings.service import get_settings

    with org_context(organisation):
        return {
            "base_currency": base_currency(organisation),
            "show_currency_code": get_settings(organisation).documents_show_currency_code,
        }


def invoice_context(invoice: Invoice) -> dict[str, Any]:
    from .posting import invoice_preview

    with org_context(invoice.organisation):
        result = invoice_preview(invoice).result
        return {
            **_body(invoice, result),
            "due_date": invoice.due_date,
            "terms": invoice.terms.name if invoice.terms_id and invoice.terms else "",
            "terms_id": invoice.terms_id,
            "amount_paid": invoice.amount_paid,
            "amount_due": result.total - Decimal(invoice.amount_paid),
            "early_discount": early_discount_line(invoice, result.total),
            # X-02-T27: the organisation's payment instructions, when it keeps any.
            "payment_instructions": _payment_instructions(invoice.organisation),
        }


def _payment_instructions(organisation: Any) -> str:
    from numo9.orgsettings.service import get_settings

    settings = get_settings(organisation)
    return str(getattr(settings, "payment_instructions", "") or "")


def early_discount_line(invoice: Invoice, total: Decimal) -> dict[str, Any] | None:
    """The invoice PDF's "Pay … by … to save …" line (E-07-T09): the early-payment discount its
    terms still offer while the window is open — what to pay, the last day, the saving."""
    from django.utils import timezone

    from numo9.documents.early_discount import document_terms

    from .receipts import already_discounted

    terms = document_terms(invoice)
    if terms is None or terms.until is None or terms.until < timezone.localdate():
        return None
    owed = total - Decimal(invoice.amount_paid)
    left = min(max(terms.full_discount - already_discounted(invoice), Decimal("0")), owed)
    if left <= 0:
        return None
    return {"amount": left, "until": terms.until, "pay": owed - left}


def credit_note_context(note: CreditNote) -> dict[str, Any]:
    from .credit_notes import credit_note_preview

    with org_context(note.organisation):
        result = credit_note_preview(note).result
        used = Decimal(note.amount_applied) + Decimal(note.amount_refunded)
        return {
            **_body(note, result),
            "accent": "#B42318",
            "credited_invoice": note.invoice.number if note.invoice_id and note.invoice else "",
            "amount_applied": note.amount_applied,
            "amount_refunded": note.amount_refunded,
            "credit_remaining": result.total - used,
        }


def sample_invoice_context() -> dict[str, Any]:
    """The theme preview's invoice: the Canadian sample of the template baseline (gap-43)."""
    base = sample_context()
    return {
        **base,
        "accent": DEFAULT_ACCENT,
        "document_number": "INV-0042",
        "draft": False,
        "terms": _("Net 30"),
        "reference": "PO 7781",
        "tax_included": False,
        "lines": [
            {**line, "discount_percent": "", "discount_amount": None, "tax_code": "HST 13 % (ON)"}
            for line in base["lines"]
        ],
        "discount_total": Decimal("0.00"),
        "taxes": [{"key": "hst_on", "name": "HST (ON) 13 %", "amount": base["tax"]}],
        "amount_paid": Decimal("0.00"),
        "amount_due": base["total"],
        "currency": "CAD",
        "notes": _("Thank you for your business. Payment by cheque or e-Transfer."),
        "issuer": {**base["issuer"], "qst_number": ""},
    }


def pay_box_context(invoice: Invoice, *, superseded: bool = False) -> dict[str, Any]:
    """The PDF's payment box (D-08-T04, T05): the invoice's chain pay link and its QR code, when
    the link is available (online payments active, invoice open with something owing — see
    ``numo9.payments.chain.invoice_pay_url``). Built at render time, never stored in a revision's
    snapshot (the URL is a credential: the database keeps only its hash). A superseded revision's
    PDF prints the **same** link — it pays the current revision (P-02 shows the banner) — so its
    box shows no amount."""
    from numo9.payments.chain import invoice_pay_url
    from numo9.payments.qr import qr_svg

    url = invoice_pay_url(invoice)
    if not url:
        return {"pay_box": None}
    return {
        "pay_box": {
            "url": url,
            "qr": qr_svg(url, "1.1in", _("QR code: pay this invoice online")),
            "superseded": superseded,
        }
    }


def _locales(kind: str, document: Any, revision: int = 0) -> Any:
    """The language frozen when the document was issued (X-02-T24); a draft: the contact's."""
    from numo9.documents.issued import issue_locales

    with org_context(document.organisation):
        return issue_locales(kind, document, revision=revision)


def _render(template: str, context: dict[str, Any], locales: Any) -> bytes:
    context = {**context, "secondary_locale": locales.secondary or ""}
    return render_pdf(template, context, locale=locales.primary)


def _in_language(locales: Any, build: Any, *args: Any, **kwargs: Any) -> dict[str, Any]:
    """Build a PDF context with the document's language active (X-02-T27): names stored per
    language (tax components, payment terms, accounts) and gettext labels come out in it."""
    with translation.override(locales.primary):
        return dict(build(*args, **kwargs))


def render_invoice_pdf(invoice: Invoice, *, locales: Any = None, pay_link: str = "") -> bytes:
    """The invoice as it stands: its current revision, stamped when it is a revision (≥ 1).
    ``pay_link`` — the online payment address to print (the send path knows it, P-02)."""
    from .revisions import stamp_context

    with org_context(invoice.organisation):
        current = invoice.current_revision if invoice.current_revision_id else None
    revision = current.revision if current is not None else 0
    locales = locales or _locales("invoice", invoice, revision)
    context = _in_language(locales, invoice_context, invoice)
    with org_context(invoice.organisation), translation.override(locales.primary):
        if current is not None:
            context.update(stamp_context(invoice, current))
        context.update(pay_box_context(invoice))  # D-08-T04: the chain pay link and its QR code
    context["pay_link"] = pay_link
    return _render(TEMPLATE, context, locales)


def revision_context(revision: Any) -> dict[str, Any]:
    """The PDF context of one revision, from its snapshot (D-03b-T14): exactly what was issued,
    with the revision stamp and, once a later revision exists, the "Superseded" watermark."""
    from .revisions import restore, stamp_context

    with org_context(revision.organisation):
        invoice = Invoice.objects.get(pk=revision.invoice_id)  # its current revision, as now
        kept = (revision.snapshot or {}).get("pdf")
        context = relabel(restore(kept)) if kept else invoice_context(invoice)
        context.update(stamp_context(invoice, revision))
        # D-08-T05: every revision's PDF carries the invoice's one chain link (pays the current)
        context.update(
            pay_box_context(invoice, superseded=revision.pk != invoice.current_revision_id)
        )
    return dict(context)


def relabel(context: dict[str, Any]) -> dict[str, Any]:
    """A kept revision's names in the active language (X-02-T28): its amounts and numbers are
    what was issued; tax component, tax code and payment-term names are stored per language, so
    a French rendition of a revision issued from an English screen reads TPS / TVQ, not GST /
    QST. Snapshots older than X-02 (no ids kept) print as stored."""
    from numo9.contacts.models import PaymentTerm
    from numo9.tax.models import TaxCode, TaxComponent

    for tax in context.get("taxes") or []:
        component = (
            TaxComponent.objects.filter(key=tax.get("key")).order_by("-effective_from").first()
        )
        if component is not None:
            tax["name"] = component.name
    for line in context.get("lines") or []:
        code = TaxCode.objects.filter(pk=line.get("tax_code_id")).first()
        if line.get("tax_code_id") and code is not None:
            line["tax_code"] = code.name
    if context.get("terms_id"):
        term = PaymentTerm.objects.filter(pk=context["terms_id"]).first()
        if term is not None:
            context["terms"] = term.name
    return context


def render_revision_pdf(revision: Any, *, locales: Any = None) -> bytes:
    locales = locales or _locales("invoice", revision.invoice, revision.revision)
    return _render(TEMPLATE, _in_language(locales, revision_context, revision), locales)


def render_credit_note_pdf(note: CreditNote, *, locales: Any = None) -> bytes:
    locales = locales or _locales("credit_note", note)
    return _render(CREDIT_NOTE_TEMPLATE, _in_language(locales, credit_note_context, note), locales)


# ---- quotes (D-02-T10) -------------------------------------------------------------------------

QUOTE_TEMPLATE = "sales/quote.html"


def deposit_amount(quote: Any) -> Decimal:
    """The deposit asked on acceptance: the amount, or the % of the total, to the cent."""
    from numo9.tax.calculator import cents

    if quote.deposit_type == "amount":
        return cents(Decimal(quote.deposit_value))
    if quote.deposit_type == "percent":
        return cents(Decimal(quote.total) * Decimal(quote.deposit_value) / 100)
    return Decimal("0.00")


def quote_context(quote: Any) -> dict[str, Any]:
    """The quote PDF's data: the baseline parts, every line (optional ones and alternatives
    marked; those not counted greyed), the tax column and the totals of the counted lines."""
    from numo9.documents.posting import result_for

    from .quotes import _preview_line, counted

    with org_context(quote.organisation):
        lines = list(quote.lines.select_related("tax_code").order_by("position", "pk"))
        flags = counted(lines)
        included = [line for line, take in zip(lines, flags, strict=True) if take]
        result = result_for(
            "quote",
            [_preview_line(line) for line in included],
            tax_mode=quote.tax_mode,
            discount_type=quote.discount_type,
            discount_value=quote.discount_value,
        )
        base = _body(
            quote, result_for("quote", [_preview_line(x) for x in lines], tax_mode=quote.tax_mode)
        )
        base.update(
            {
                "lines": [
                    {
                        "description": line.description,
                        "quantity": f"{line.quantity.normalize():f}",
                        "unit": line.unit_price,
                        "tax_code": line.tax_code.name if line.tax_code else "",
                        "tax": line.tax_amount,
                        "amount": line.amount,
                        "is_optional": line.is_optional,
                        "alternative_group": line.alternative_group,
                        "counted": take,
                    }
                    for line, take in zip(lines, flags, strict=True)
                ],
                "has_choices": any(line.is_optional or line.alternative_group for line in lines),
                "subtotal": result.subtotal,
                "discount_total": result.discount_total,
                "tax_total": result.tax_total,
                "total": result.total,
                "taxes": [
                    {"key": key, "name": tax["name"], "amount": result.tax_by_component.get(key)}
                    for tax in base["taxes"]
                    if (key := tax["key"]) and result.tax_by_component.get(key)
                ],
                "title": quote.title,
                "summary": quote.summary,
                "expiry_date": quote.expiry_date,
                "deposit": deposit_amount(quote) if quote.deposit_type != "none" else None,
                "acceptance": _acceptance(quote),
            }
        )
        return base


def _acceptance(quote: Any) -> dict[str, Any] | None:
    """The e-signature block (X-02-T31): who accepted online, when, and the evidence hash."""
    from .models import QuoteAcceptance

    found = QuoteAcceptance.objects.filter(quote=quote).first()
    if found is None:
        return None
    return {
        "name": found.typed_name,
        "date": found.accepted_at.date(),
        "sha": found.pdf_sha256,
    }


def render_quote_pdf(quote: Any, *, locales: Any = None) -> bytes:
    locales = locales or _locales("quote", quote)
    return _render(QUOTE_TEMPLATE, _in_language(locales, quote_context, quote), locales)
