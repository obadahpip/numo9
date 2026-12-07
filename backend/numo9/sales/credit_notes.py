"""Credit notes: approval and posting (D-06-T03), refunds (D-06-T05), applying them (D-06-T04).

``credit_note_preview(note)`` — the journal the credit note will post: the D-01 posting preview of
its lines as a ``credit_note`` — the invoice's lines **on the other side**: Dr each line's revenue
account, Dr **each tax control account separately** (GST/HST payable, PST payable, QST payable),
Cr Accounts receivable with the customer. The tax reverses in the period of the **credit note's
date** (G-03 rule: the journal's date is the credit note's).

``approve(note, user)`` — in one transaction: lock the credit note, refuse what can't be
approved (not a draft or awaiting approval; a line with an amount but no account; a total of zero
or below), store the server's figures, take the number (``CN-0001``, A-05 sequence, gap-free —
a refused posting gives it back) and post the preview's journal through the posting engine (C-02:
AR lock date, closed periods, every journal rule) with the credit note as its source. A credit
note for an invoice must be the same customer's, and an invoice that is posted and not void.
"""

from __future__ import annotations

import contextlib
import datetime as dt
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.currencies.conversion import fix_rate_or_refuse, preview_rate
from numo9.documents.posting import Preview, preview
from numo9.ledger.models import JournalType
from numo9.ledger.renumber import acting_as
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.orgsettings.locks import assert_not_locked
from numo9.orgsettings.models import DocType, LockModule
from numo9.orgsettings.numbering import allocate_number
from numo9.tenancy.context import org_context

from . import fx
from .models import (
    CreditApplication,
    CreditNote,
    CreditNoteRefund,
    CreditNoteStatus,
    Invoice,
    InvoiceStatus,
)
from .period_checks import assert_postable
from .posting import InvoiceRefused, preview_lines, store_figures

SOURCE_TYPE = "sales.credit_note"
REFUND_SOURCE = "sales.credit_note_refund"
KIND = "credit_note"
ZERO = Decimal("0.00")
CENT = Decimal("0.01")
#: Posted credit notes with something left to use.
USABLE = (CreditNoteStatus.APPROVED, CreditNoteStatus.PARTIALLY_APPLIED)


class CreditNoteRefused(InvoiceRefused):
    """A credit note action the rules refuse (``code`` names the rule)."""


def _refuse(message: str, code: str, **params: Any) -> CreditNoteRefused:
    return CreditNoteRefused(message, code=code, params=params or None)


def credit_note_preview(note: CreditNote) -> Preview:
    with org_context(note.organisation):
        return preview(
            KIND,
            note.date,
            preview_lines(note),
            tax_mode=note.tax_mode,
            discount_type=note.discount_type,
            discount_value=note.discount_value,
            contact=note.contact,
            currency=note.currency,
            exchange_rate=preview_rate(note),  # R-02-T03
        )


def recalculate(note: CreditNote) -> CreditNote:
    """Store the calculator's figures on a draft (the editor's save)."""
    from numo9.documents.posting import result_for

    with org_context(note.organisation), transaction.atomic():
        result = result_for(
            KIND,
            preview_lines(note),
            tax_mode=note.tax_mode,
            discount_type=note.discount_type,
            discount_value=note.discount_value,
        )
        store_figures(note, result)
        note.save(update_fields=["subtotal", "discount_total", "tax_total", "total", "updated_at"])
        return note


def assign_number(note: CreditNote) -> str:
    """The credit note's number, taken once (the invoice rule, D-03a-T02)."""
    with org_context(note.organisation), transaction.atomic():
        locked = CreditNote._base_manager.select_for_update().get(pk=note.pk)
        if locked.number:
            note.number = locked.number
            return locked.number
        number = allocate_number(DocType.CREDIT_NOTE, note.organisation)
        CreditNote._base_manager.filter(pk=note.pk).update(number=number)
        note.number = number
        return number


def approve(note: CreditNote, user: Any, *, late_adjustment: bool = False) -> CreditNote:
    """Approve and post (module docstring); returns the approved credit note.

    D-06-T06 — the rule of invoices (D-03a-T04, D-03b-T10): a date on or before the AR lock is
    refused naming the lock; a date in a filed GST/HST (or QST) period is refused naming the
    period, unless ``late_adjustment`` — then the credit note posts on its own date and its tax
    goes on the next open return (line 107, less net tax: G-03-T08)."""
    from numo9.tax.returns import late_adjustments

    person = user if getattr(user, "is_authenticated", False) else None
    with (
        org_context(note.organisation),
        transaction.atomic(),
        acting_as(person),
        late_adjustments() if late_adjustment else contextlib.nullcontext(),
    ):
        locked = CreditNote._base_manager.select_for_update().get(pk=note.pk)
        if locked.status not in (CreditNoteStatus.DRAFT, CreditNoteStatus.AWAITING_APPROVAL):
            raise _refuse(
                _("%(note)s is already %(status)s."),
                "sales.credit_note.not_draft",
                note=str(locked),
                status=str(CreditNoteStatus(locked.status).label).lower(),
            )
        invoice = locked.invoice
        if invoice is not None and (
            invoice.contact_id != locked.contact_id
            or not invoice.is_posted
            or invoice.status == InvoiceStatus.VOID
        ):
            raise _refuse(
                _("A credit note can credit only an approved invoice of the same customer."),
                "sales.credit_note.invoice_mismatch",
            )
        fix_rate_or_refuse(locked, _refuse)  # R-02-T03
        shown = credit_note_preview(locked)
        if not shown.complete:
            raise _refuse(
                _("Every line with an amount needs an account before the credit note is approved."),
                "sales.credit_note.incomplete",
            )
        if shown.result.total <= ZERO:
            raise _refuse(
                _("A credit note's total must be more than zero."),
                "sales.credit_note.total_not_positive",
            )
        assert_postable(locked, shown.lines, shown.date, person, "approve")
        store_figures(locked, shown.result)
        number = assign_number(locked)
        entry = post_journal(
            shown.spec(
                source_type=SOURCE_TYPE,
                source_id=str(locked.public_id),
                narration=_("Credit note %(number)s — %(contact)s")
                % {"number": number, "contact": locked.contact.display_name},
            ),
            organisation=locked.organisation,
            user=person,
            module=LockModule.AR,
        )
        locked.number = number
        from numo9.inventory.sales_hooks import credit_note_posted

        credit_note_posted(locked, person)  # H-04: lines returned to stock come back in
        locked.status = CreditNoteStatus.APPROVED
        locked.journal_entry = entry
        locked.approved_by = person
        locked.approved_at = timezone.now()
        locked.version += 1
        locked.save()
        from numo9.documents.issued import freeze

        freeze("credit_note", locked, user=person)  # X-02-T24: issue language frozen
        from numo9.inventory.sales_hooks import sales_facts

        sales_facts(locked)  # H-09: the credit note's rows of the analytics facts
        from numo9.timesheets.billing_sync import credit_note_approved

        credit_note_approved(locked)  # J-03-T06: credited in full → the entries are released
        return locked


# ---- using a credit note: refunds (D-06-T05) and applications (D-06-T04) ------------------------


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def _money(value: Any) -> Decimal:
    return Decimal(value or 0).quantize(CENT)


def refresh_note_status(note: CreditNote) -> str:
    """Write the note's use status (module docstring) on the row given (locked by the caller)."""
    if note.status not in (*USABLE, CreditNoteStatus.APPLIED):
        return str(note.status)
    used = _money(note.amount_applied) + _money(note.amount_refunded)
    if _money(note.remaining) <= ZERO:
        status = CreditNoteStatus.APPLIED
    elif used > ZERO:
        status = CreditNoteStatus.PARTIALLY_APPLIED
    else:
        status = CreditNoteStatus.APPROVED
    if status != note.status:
        note.status = status
        note.save(update_fields=["status", "updated_at"])
    return str(status)


def _usable(note: CreditNote) -> CreditNote:
    """Lock the note; refuse one that can't be used (draft, void, nothing left)."""
    locked: CreditNote = CreditNote._base_manager.select_for_update().get(pk=note.pk)
    if locked.status not in USABLE or _money(locked.remaining) <= ZERO:
        raise _refuse(
            _(
                "%(note)s has nothing left to use: only an approved credit note with an amount "
                "left can be applied or refunded."
            ),
            "sales.credit_note.not_open",
            note=str(locked),
        )
    return locked


def refund_credit_note(
    note: CreditNote,
    bank_account: Any,
    date: dt.date,
    amount: Decimal,
    user: Any = None,
    *,
    reference: str = "",
    override_reason: str = "",
) -> CreditNoteRefund:
    """Pay part of a credit note back to the customer (module docstring)."""
    from .receipts import ar_account

    person = _person(user)
    value = _money(amount)
    with org_context(note.organisation), transaction.atomic(), acting_as(person):
        # The money leaves a bank account: its lock date applies, as well as the AR lock the
        # posting engine checks (``module=AR``).
        assert_not_locked(note.organisation, LockModule.BANK, date, person)
        locked = _usable(note)
        left = _money(locked.remaining)
        if value <= ZERO or value > left:
            raise _refuse(
                _("Refund between 0.01 and %(left)s: what %(note)s has left.")
                % {"left": f"{left:.2f}", "note": str(locked)},
                "sales.credit_note.over_refund",
                left=f"{left:.2f}",
            )
        if date < locked.date:
            raise _refuse(
                _("A refund can't be dated before its credit note (%(date)s).")
                % {"date": locked.date.isoformat()},
                "sales.credit_note.refund_before_note",
                date=locked.date.isoformat(),
            )
        refund = CreditNoteRefund(
            organisation=locked.organisation,
            credit_note=locked,
            bank_account=bank_account,
            date=date,
            amount=value,
            reference=" ".join((reference or "").split()),
            created_by=person,
        )
        refund.save()
        label = _("Credit note %(number)s") % {"number": locked.number}
        lines = [
            LineSpec(ar_account(), debit=value, contact=locked.contact, description=label),
            LineSpec(bank_account.gl_account, credit=value),
        ]
        if fx.foreign(locked):  # R-02: at the CAD the note carried; the difference realised
            from numo9.currencies.conversion import refund_rate, settlement_lines

            lines = settlement_lines(
                control=ar_account(),
                contact=locked.contact,
                money=bank_account.gl_account,
                currency=locked.currency,
                value=value,
                carried_rate=fx.rate_of(locked),
                money_rate=refund_rate(
                    locked.organisation, locked.currency, bank_account, date, _refuse
                ),
                money_out=True,
                organisation=locked.organisation,
                description=label,
            )
        refund.journal_entry = post_journal(
            JournalSpec(
                date=date,
                type=JournalType.PAYMENT,
                narration=_("Refund of credit note %(number)s to %(contact)s")
                % {"number": locked.number, "contact": locked.contact.display_name},
                source_type=REFUND_SOURCE,
                source_id=str(refund.public_id),
                lines=lines,
            ),
            organisation=locked.organisation,
            user=person,
            module=LockModule.AR,
            override_reason=override_reason,  # a refund overdrawing the bank (F-07 cash control)
        )
        refund.save(update_fields=["journal_entry"])
        locked.amount_refunded = _money(locked.amount_refunded) + value
        locked.save(update_fields=["amount_refunded", "updated_at"])
        refresh_note_status(locked)
        note.status, note.amount_refunded = locked.status, locked.amount_refunded
        return refund


def apply_credit_note(
    note: CreditNote,
    plan: Iterable[tuple[Invoice, Decimal]],
    user: Any = None,
    *,
    date: dt.date | None = None,
) -> list[CreditApplication]:
    """Use a credit note on one or more invoices (module docstring)."""
    from .allocations import OPEN_STATUSES, open_balance
    from .invoice_status import refresh_status

    person = _person(user)
    wanted = [(invoice, _money(amount)) for invoice, amount in plan]
    with org_context(note.organisation), transaction.atomic():
        locked = _usable(note)
        if not wanted or any(amount <= ZERO for _invoice, amount in wanted):
            raise _refuse(
                _("Each amount applied is more than zero."), "sales.credit_note.not_positive"
            )
        total = sum((amount for _invoice, amount in wanted), ZERO)
        left = _money(locked.remaining)
        if total > left:
            raise _refuse(
                _("That applies %(total)s, but %(note)s has only %(left)s left.")
                % {"total": f"{total:.2f}", "note": str(locked), "left": f"{left:.2f}"},
                "sales.credit_note.over_credit",
                total=f"{total:.2f}",
                left=f"{left:.2f}",
            )
        day = date or locked.date
        if day < locked.date:
            raise _refuse(
                _("A credit note can't be applied before its date (%(date)s).")
                % {"date": locked.date.isoformat()},
                "sales.credit_note.applied_before_note",
                date=locked.date.isoformat(),
            )
        made: list[CreditApplication] = []
        for invoice, amount in wanted:
            row: Invoice = Invoice._base_manager.select_for_update().get(pk=invoice.pk)
            if (
                row.organisation_id != locked.organisation_id
                or row.contact_id != locked.contact_id
                or row.currency != locked.currency
                or row.status not in OPEN_STATUSES
                or row.deleted_at is not None
            ):
                raise _refuse(
                    _(
                        "%(note)s can be applied only to an open invoice of the same customer, "
                        "in the same currency: %(invoice)s isn't one."
                    )
                    % {"note": str(locked), "invoice": row.number or str(row)},
                    "sales.credit_note.wrong_invoice",
                    invoice=row.number or str(row),
                )
            owed = open_balance(row)  # the current revision's total − paid − credited
            if amount > owed:
                raise _refuse(
                    _("%(invoice)s has %(owed)s open: %(amount)s is more than it is owed.")
                    % {"invoice": row.number, "owed": f"{owed:.2f}", "amount": f"{amount:.2f}"},
                    "sales.credit_note.over_invoice",
                    invoice=row.number,
                    owed=f"{owed:.2f}",
                    amount=f"{amount:.2f}",
                )
            exchange: dict[str, Any] = {}
            if fx.foreign(row):  # R-02-T04: the note's CAD against the invoice's
                relieved = fx.relief(row, amount, closes=amount == owed)
                exchange = {
                    "base_amount": relieved,
                    "realised_fx": fx.carried(amount, fx.rate_of(locked)) - relieved,
                }
            application = CreditApplication(
                organisation=row.organisation,
                credit_note=locked,
                invoice=row,
                amount=amount,
                date=day,
                created_by=person,
                **exchange,
            )
            application.save()
            if application.realised_fx:
                application.fx_entry = fx.post_fx(
                    organisation=row.organisation,
                    contact=row.contact,
                    date=day,
                    realised=Decimal(application.realised_fx),
                    currency=row.currency,
                    narration=_("Exchange gain or loss on %(invoice)s")
                    % {"invoice": row.number or row},
                    source_id=str(row.public_id),
                    person=person,
                )
                application.save(update_fields=["fx_entry"])
            refresh_status(row)  # Partially paid / Paid (D-05-T07)
            made.append(application)
        locked.amount_applied = _money(locked.amount_applied) + total
        locked.save(update_fields=["amount_applied", "updated_at"])
        refresh_note_status(locked)
        note.status, note.amount_applied = locked.status, locked.amount_applied
        return made


def unapply_credit_note(application: CreditApplication, user: Any = None) -> CreditApplication:
    """Remove an application: kept with the time it was removed; the invoice owes it again and the
    credit note has it back."""
    from .invoice_status import refresh_status

    with org_context(application.organisation), transaction.atomic():
        row: CreditApplication = CreditApplication._base_manager.select_for_update().get(
            pk=application.pk
        )
        if row.reversed_at is not None:
            return row
        locked = CreditNote._base_manager.select_for_update().get(pk=row.credit_note_id)
        invoice = Invoice._base_manager.select_for_update().get(pk=row.invoice_id)
        fx.undo_fx(row, person=_person(user))  # R-02-T04
        row.reversed_at = timezone.now()
        row.save(update_fields=["reversed_at"])
        locked.amount_applied = max(ZERO, _money(locked.amount_applied) - _money(row.amount))
        locked.save(update_fields=["amount_applied", "updated_at"])
        refresh_note_status(locked)
        refresh_status(invoice)
        return row


# ---- "Credit this invoice" (D-06-T02) -----------------------------------------------------------

#: The header fields a credit note takes from the invoice's current revision.
CREDIT_HEADER = (
    "contact_id", "currency", "tax_mode", "discount_type", "discount_value",
    "ship_to_country", "ship_to_province",
)  # fmt: skip


def credit_invoice(
    invoice: Invoice, user: Any = None, *, date: dt.date | None = None
) -> CreditNote:
    """A draft credit note copying the invoice's current revision (module docstring)."""
    from numo9.audit import service as audit

    from .models import CreditNoteLine
    from .quotes import local_today
    from .revisions import DOCUMENT_LINE_FIELDS, restore

    person = _person(user)
    with org_context(invoice.organisation), transaction.atomic():
        row: Invoice = Invoice._base_manager.select_related("current_revision").get(pk=invoice.pk)
        current = row.current_revision
        if not row.is_posted or row.status == InvoiceStatus.VOID or current is None:
            raise _refuse(
                _("Only an approved invoice that isn't void can be credited."),
                "sales.credit_note.invoice_not_posted",
            )
        document = restore((current.snapshot or {}).get("document") or {})
        header = document.get("header") or {}
        note = CreditNote(
            organisation=row.organisation,
            invoice=row,
            date=date or local_today(row.organisation),
            reference=current.number_display or row.number,
            created_by=person,
            **{name: header[name] for name in CREDIT_HEADER if name in header},
        )
        note.save()
        for position, line in enumerate(document.get("lines") or []):
            values = {name: line[name] for name in DOCUMENT_LINE_FIELDS if name in line}
            values.pop("billable_key", None)  # J-03: the key stays with the invoice's line
            values["position"] = position
            values["tracking"] = dict(values.get("tracking") or {})
            CreditNoteLine(organisation=row.organisation, document=note, **values).save()
        note = recalculate(note)
        audit.record(
            "sales.credit_note.copied",
            obj=note,
            meta={
                "from": f"invoice {current.number_display or row.number}",
                "revision": current.revision,
            },
            actor=person,
        )
        return note
