"""Invoice approval and posting (D-03a-T03).

``invoice_preview(invoice)`` — the journal the invoice will post: the D-01 posting preview of its
lines (``numo9.documents.posting.preview``) — Dr Accounts receivable, Cr each line's revenue
account, Cr **each tax control account separately** (GST/HST payable, PST payable, QST payable).

``approve(invoice, user)`` — in **one transaction**: lock the invoice, refuse what can't be
approved (not a draft or awaiting approval; a line with an amount but no account; a total of
zero or below — a negative invoice is a credit note; the customer's credit limit in block mode
without an approved override, D-03a-T06), store the server's figures on the header
and lines, take the number (D-03a-T02), and post the preview's journal through the posting
engine (C-02: lock dates of the AR module, closed periods, every journal rule) with the invoice
as its source. All or nothing: a refused posting leaves the invoice a draft without a number.
The posted journal **is** the preview's lines — what the screen showed is what posts.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.contacts.credit import assert_credit
from numo9.currencies.conversion import fix_rate_or_refuse, preview_rate
from numo9.documents.posting import Preview, PreviewLine, preview
from numo9.ledger.models import LedgerError
from numo9.ledger.renumber import acting_as
from numo9.ledger.services import post_journal
from numo9.orgsettings.models import LockModule
from numo9.tenancy.context import org_context

from .credit import DOCUMENT_TYPE as CREDIT_DOCUMENT
from .models import CreditNote, Invoice, InvoiceStatus
from .numbering import assign_number
from .period_checks import assert_postable

SOURCE_TYPE = "sales.invoice"
ZERO = Decimal("0.00")
#: ``(invoice, user) → None``, called at the end of ``approve`` inside its transaction — the
#: invoice's chain pay link (D-08-T02, ``numo9.payments.chain``) registers here.
APPROVAL_LISTENERS: list[Callable[[Invoice, Any], None]] = []


class InvoiceRefused(LedgerError):
    """An invoice action the rules refuse (``code`` names the rule)."""


def preview_lines(invoice: Invoice | CreditNote) -> list[PreviewLine]:
    return [
        PreviewLine(
            account=line.account,
            quantity=line.quantity,
            unit_price=line.unit_price,
            discount_type=line.discount_type,
            discount_value=line.discount_value,
            tax_code=line.tax_code,
            description=line.description,
            tracking=dict(line.tracking or {}),
            project=line.project_id,
            tax_overridden=line.tax_overridden,
        )
        for line in invoice.lines.select_related("account", "tax_code").order_by("position", "pk")
    ]


def invoice_preview(invoice: Invoice) -> Preview:
    with org_context(invoice.organisation):
        return preview(
            "invoice",
            invoice.date,
            preview_lines(invoice),
            tax_mode=invoice.tax_mode,
            discount_type=invoice.discount_type,
            discount_value=invoice.discount_value,
            contact=invoice.contact,
            currency=invoice.currency,
            exchange_rate=preview_rate(invoice),  # R-02-T03
        )


def store_figures(invoice: Invoice | CreditNote, result: Any) -> None:
    """The calculator's figures on the header and each line (server-authoritative)."""
    lines = list(invoice.lines.order_by("position", "pk"))
    for line, figures in zip(lines, result.lines, strict=True):
        line.net = figures.exclusive  # before tax, after every discount
        line.tax_amount = figures.tax
        line.amount = figures.net  # the line's Amount column (gross − line discount)
        line.save(update_fields=["net", "tax_amount", "amount", "updated_at"])
    invoice.subtotal = result.subtotal
    invoice.discount_total = result.discount_total
    invoice.tax_total = result.tax_total
    invoice.total = result.total


def recalculate(invoice: Invoice) -> Invoice:
    """Store the calculator's figures on a draft (what the editor does on save): the totals the
    lists, the duplicate check (D-03a-T08) and the exposure read."""
    with org_context(invoice.organisation), transaction.atomic():
        from numo9.documents.posting import result_for

        result = result_for(
            "invoice",
            preview_lines(invoice),
            tax_mode=invoice.tax_mode,
            discount_type=invoice.discount_type,
            discount_value=invoice.discount_value,
        )
        store_figures(invoice, result)
        invoice.save(
            update_fields=["subtotal", "discount_total", "tax_total", "total", "updated_at"]
        )
        return invoice


def _refuse(message: str, code: str, **params: Any) -> InvoiceRefused:
    return InvoiceRefused(message, code=code, params=params or None)


def approve(invoice: Invoice, user: Any) -> Invoice:
    """Approve and post (module docstring); returns the approved invoice."""
    person = user if getattr(user, "is_authenticated", False) else None
    with org_context(invoice.organisation), transaction.atomic(), acting_as(person):
        locked = Invoice._base_manager.select_for_update().get(pk=invoice.pk)
        if locked.status not in (InvoiceStatus.DRAFT, InvoiceStatus.AWAITING_APPROVAL):
            raise _refuse(
                _("%(invoice)s is already %(status)s."),
                "sales.invoice.not_draft",
                invoice=str(locked),
                status=str(InvoiceStatus(locked.status).label).lower(),
            )
        fix_rate_or_refuse(locked, _refuse)  # R-02-T03: the rate of its date, stored with it
        shown = invoice_preview(locked)
        if not shown.complete:
            raise _refuse(
                _("Every line with an amount needs an account before the invoice is approved."),
                "sales.invoice.incomplete",
            )
        if shown.result.total <= ZERO:
            raise _refuse(
                _(
                    "An invoice's total must be more than zero: for money owed to the customer, "
                    "issue a credit note."
                ),
                "sales.invoice.total_not_positive",
            )
        # D-03a-T06: the customer's credit limit — warn posts with the warning, block refuses
        # unless an approved override for this invoice covers it (used up here).
        credit = assert_credit(
            locked.contact,
            shown.result.total,
            user=person,
            document_type=CREDIT_DOCUMENT,
            document_ref=str(locked.public_id),
        )
        # D-03a-T04: the AR lock and filed GST/HST periods, named, before a number is used.
        assert_postable(locked, shown.lines, shown.date, person, "approve")
        store_figures(locked, shown.result)
        number = assign_number(locked)
        entry = post_journal(
            shown.spec(
                source_type=SOURCE_TYPE,
                source_id=str(locked.public_id),
                narration=_("Invoice %(number)s — %(contact)s")
                % {"number": number, "contact": locked.contact.display_name},
            ),
            organisation=locked.organisation,
            user=person,
            module=LockModule.AR,
        )
        locked.number = number
        locked.status = InvoiceStatus.APPROVED
        locked.journal_entry = entry
        locked.approved_by = person
        locked.approved_at = timezone.now()
        locked.version += 1
        locked.save()
        # D-03b-T03: revision 0 — every posted invoice has a current revision.
        from .revisions import start_revisions

        revision = start_revisions(locked, entry, person)
        from numo9.timesheets.billing_sync import sync_invoice

        sync_invoice(locked)  # J-03-T06: billed entries now carried by revision 0
        from numo9.inventory.sales_hooks import invoice_posted

        invoice_posted(locked, revision, person)  # H-04: issue tracked stock, post its COGS
        from numo9.inventory.sales_hooks import sales_facts

        sales_facts(locked)  # H-09: the invoice's rows of the analytics facts
        from numo9.public_api.events import invoice_posted as publish_posted

        publish_posted(locked)  # W-01-T21: webhook event, in the approval's transaction
        for listener in APPROVAL_LISTENERS:
            listener(locked, person)  # D-08-T02: chain pay link
        locked.credit_warning = credit.message  # type: ignore[attr-defined]
        return locked


# ---- void (D-03a-T07) --------------------------------------------------------------------------


class _Reversed:
    """A posted line as its reversal posts it (debit and credit swapped)."""

    def __init__(self, line: Any) -> None:
        self.account, self.debit, self.credit = line.account, line.credit, line.debit


VOIDABLE = (InvoiceStatus.APPROVED, InvoiceStatus.SENT)


def void(invoice: Invoice, user: Any, *, date: Any = None, reason: str = "") -> Invoice:
    """Void a posted invoice: its journal is reversed (C-02 ``reverse``) on ``date`` — the
    invoice's own date by default, checked against the AR lock date and closed periods — the
    status becomes Void, the **number is kept**, and the void is audited with the reason. An
    invoice with payments can't be voided (remove the payments first); a draft is deleted, not
    voided."""
    from numo9.audit import service as audit
    from numo9.ledger.services import reverse

    person = user if getattr(user, "is_authenticated", False) else None
    with org_context(invoice.organisation), transaction.atomic(), acting_as(person):
        locked = Invoice._base_manager.select_for_update().get(pk=invoice.pk)
        if locked.is_opening:  # C-05-T03: it posted nothing; the opening journal carries it
            raise _refuse(
                _("%(invoice)s can't be voided: %(why)s"),
                "sales.invoice.not_voidable",
                invoice=str(locked),
                why=_(
                    "it's an opening balance of the conversion — correct it with a correcting "
                    "opening journal."
                ),
            )
        if locked.status not in VOIDABLE or locked.amount_paid:
            raise _refuse(
                _("%(invoice)s can't be voided: %(why)s"),
                "sales.invoice.not_voidable",
                invoice=str(locked),
                why=_("remove its payments first.")
                if locked.amount_paid
                else _("only approved or sent invoices can be voided."),
            )
        assert locked.journal_entry is not None  # noqa: S101 — posted statuses have one (DB check)
        assert_postable(  # D-03a-T04: named refusals for the void date
            locked,
            [_Reversed(line) for line in locked.journal_entry.lines.select_related("account")],
            date or locked.date,
            person,
            "void",
        )
        reversal = reverse(
            locked.journal_entry,
            date=date or locked.date,
            narration=_("Void of invoice %(number)s") % {"number": locked.number},
            user=person,
            module=LockModule.AR,
        )
        from numo9.inventory.sales_hooks import invoice_voided

        invoice_voided(locked, person, date or locked.date)  # H-04: the stock comes back
        from numo9.timesheets.billing_sync import release_invoice
        from numo9.timesheets.models import ReleaseReason

        release_invoice(locked, ReleaseReason.INVOICE_VOIDED)  # J-03-T06: entries billable again
        previous = locked.status
        locked.status = InvoiceStatus.VOID
        locked.void_entry = reversal
        locked.voided_at = timezone.now()
        locked.version += 1
        locked.save()
        from numo9.inventory.sales_hooks import sales_facts

        sales_facts(locked)  # H-09: the void rows of the analytics facts
        audit.record(
            "sales.invoice.voided",
            obj=locked,
            changes={"status": [previous, InvoiceStatus.VOID]},
            meta={"number": locked.number, "reason": " ".join((reason or "").split())},
            actor=person,
        )
        from numo9.public_api.events import invoice_voided as publish_voided

        publish_voided(locked)  # W-01-T21: webhook event, in the void's transaction
        return locked
