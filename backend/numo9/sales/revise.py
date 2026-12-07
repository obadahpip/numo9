"""Saving a revision of a posted invoice (D-03b, ADR-0006).

Concurrency (D-03b-T06): ``lock_for_revision(invoice, version)`` — inside the saving
transaction, ``SELECT … FOR UPDATE`` on the invoice, then compare its ``version`` with the one the
editor opened (``RevisionDraft.base_version``). A mismatch is a ``RevisionConflict`` (HTTP 409,
``sales.revision.conflict``, carrying the invoice's current version): someone else saved first,
nothing is written, and the editor offers to reload. Two simultaneous saves of the same version
are serialised by the row lock: the first saves, the second sees the new version and is refused —
never a lost update.

Numbering (D-03b-T08): ``next_revision(locked)`` gives the revision's number — one more than the
highest the invoice has — and is called only once the invoice row is locked, in the transaction
that posts the revision. Saves of the same invoice wait for each other on that lock, so the
suffixes are sequential ("101-1", "101-2", …) whatever the concurrency, and gap-free: a save that
fails rolls its number back with everything else, and the next one takes it.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.ledger.models import LedgerError

from .models import Invoice


class RevisionConflict(LedgerError):
    """Someone else saved the invoice since it was opened (409)."""

    status_code = 409

    def __init__(self, invoice: Invoice, version: int) -> None:
        super().__init__(
            _(
                "Someone else revised %(invoice)s since you opened it: reload it to see their "
                "changes."
            )
            % {"invoice": invoice.number or str(invoice)},
            code="sales.revision.conflict",
            params={"version": str(invoice.version), "opened": str(version)},
        )
        self.current_version = invoice.version


def lock_for_revision(invoice: Invoice | Any, version: int) -> Invoice:
    """Lock the invoice row and check the version (module docstring); call inside the saving
    transaction. Returns the locked invoice."""
    locked: Invoice = Invoice._base_manager.select_for_update().get(pk=invoice.pk)
    if locked.version != version:
        raise RevisionConflict(locked, version)
    return locked


def next_revision(locked: Invoice) -> int:
    """The number of the invoice's next revision (module docstring): call with the invoice row
    locked (``lock_for_revision``), inside the transaction that records the revision."""
    from django.db.models import Max

    from .models import InvoiceRevision

    top = InvoiceRevision._base_manager.filter(invoice_id=locked.pk).aggregate(top=Max("revision"))
    return int(top["top"] if top["top"] is not None else -1) + 1


# ---- posting a revision (D-03b-T07) ------------------------------------------------------------

#: Posted invoices that can be revised (a void invoice can't).
REVISABLE = ("approved", "sent", "partially_paid", "paid")


class RevisionRefused(LedgerError):
    """A revision the posting rules refuse (``code`` names the rule)."""


def _apply(invoice: Invoice, draft: Any) -> None:
    """Write the draft's header and lines on the invoice rows (they hold the current revision)."""
    from .models import InvoiceLine
    from .revisions import DOCUMENT_FIELDS, DOCUMENT_LINE_FIELDS

    for name in DOCUMENT_FIELDS:
        if name in draft.header:
            setattr(invoice, name, draft.header[name])
    invoice.save()
    InvoiceLine._base_manager.filter(document=invoice).delete()
    for position, line in enumerate(draft.lines):
        values = {name: line[name] for name in DOCUMENT_LINE_FIELDS if name in line}
        values["position"] = position
        values.setdefault("tracking", {})
        InvoiceLine(organisation=invoice.organisation, document=invoice, **values).save()


def revise(invoice: Invoice, draft: Any, user: Any = None, *, late_adjustment: bool = False) -> Any:
    """Save ``draft`` as the invoice's next revision, in **one transaction** (ADR-0006):

    1. lock the invoice and compare the version the draft was opened at (T06: conflict, 409);
    2. validate the change (T05) — a void invoice isn't revised;
    3. write the draft on the invoice rows and recalculate them (the server's figures);
    4. the lock rules (D-03b-T10) on the invoice date **and** on the date of the version it
       reverses: the AR lock refuses, naming it, late or not; a filed GST/HST (QST) period
       refuses naming the period and its confirmation — unless the period is unlocked or
       ``late_adjustment`` is set: then the journals post into the filed period and their tax
       difference is reported on the next open return (T11, G-03-T08): the reversal's tax and
       the new tax are carried there as late adjustments of the revision's two journals (the
       filed return never changes), their net — the revision's tax difference — in the audit
       event (``late_adjustment_summary``);
    5. **reverse** the previous revision's journal (on its own date: the old posting nets to
       zero where it was) and **post** the new revision's journal (on the invoice date), through
       the posting engine;
    6. record revision n + 1 ("101-1", numbered under the row lock, T08) with its snapshot,
       totals, reason and **both journals**; the previous one is superseded;
       ``current_revision`` and ``journal_entry`` move to it; the audit event has the field
       diffs (T15); the event ``invoice.revised`` goes in the outbox (T17).

    7. payments stay allocated (D-03b-T09); when what covers the invoice is more than its new
       total, the excess is released (``release_excess``) — to a customer credit.

    Any failure rolls everything back: never a reversal without its re-post."""
    import contextlib

    from django.db import transaction
    from django.utils import timezone

    from numo9.ledger.renumber import acting_as
    from numo9.ledger.services import post_journal, reverse
    from numo9.orgsettings.models import LockModule
    from numo9.tax.returns import late_adjustments
    from numo9.tenancy.context import org_context

    from .models import InvoiceRevision
    from .period_checks import assert_postable
    from .posting import SOURCE_TYPE, invoice_preview, store_figures
    from .revisions import (
        display_number,
        late_adjustment_summary,
        record_revision_event,
        revision_snapshot,
        validate_revision,
    )

    person = user if getattr(user, "is_authenticated", False) else None
    with (
        org_context(invoice.organisation),
        transaction.atomic(),
        acting_as(person),
        late_adjustments() if late_adjustment else contextlib.nullcontext(),
    ):
        locked = lock_for_revision(invoice, draft.base_version)
        if locked.status not in REVISABLE or locked.current_revision is None:
            raise RevisionRefused(
                _("%(invoice)s can't be revised: only a posted invoice that isn't void can."),
                code="sales.revision.not_revisable",
                params={"invoice": str(locked)},
            )
        validate_revision(locked, draft)
        previous = InvoiceRevision._base_manager.select_for_update().get(
            pk=locked.current_revision.pk
        )
        before = previous.snapshot
        _apply(locked, draft)
        shown = invoice_preview(locked)
        if not shown.complete:
            raise RevisionRefused(
                _("Every line with an amount needs an account before the revision is saved."),
                code="sales.revision.incomplete",
            )
        if shown.result.total <= 0:
            raise RevisionRefused(
                _("An invoice's total stays above zero: credit the customer with a credit note."),
                code="sales.revision.total_not_positive",
            )
        assert_postable(locked, shown.lines, shown.date, person, "revise")
        store_figures(locked, shown.result)
        locked.save(update_fields=["subtotal", "discount_total", "tax_total", "total"])
        number = next_revision(locked)  # under the row lock: sequential, gap-free (T08)
        shown_as = display_number(locked.number, number)
        posted = previous.journal_post or locked.journal_entry
        if posted is None:  # pragma: no cover — a posted invoice has its journal (DB check)
            raise RevisionRefused(_("The invoice has no posted journal."), code="sales.revision")
        # T10: the reversal posts on the previous version's date — the same lock rules apply there
        # (an invoice dated in a filed period can't move out of it without a late adjustment).
        assert_postable(
            locked, posted.lines.select_related("account"), posted.date, person, "revise"
        )
        reversal = reverse(
            posted,
            date=posted.date,
            narration=_("Reversal of invoice %(number)s, revised as %(revision)s")
            % {"number": previous.number_display or locked.number, "revision": shown_as},
            user=person,
            module=LockModule.AR,
        )
        entry = post_journal(
            shown.spec(
                source_type=SOURCE_TYPE,
                source_id=str(locked.public_id),
                narration=_("Invoice %(number)s — %(contact)s")
                % {"number": shown_as, "contact": locked.contact.display_name},
            ),
            organisation=locked.organisation,
            user=person,
            module=LockModule.AR,
        )
        locked.refresh_from_db()
        revision = InvoiceRevision(
            organisation=locked.organisation,
            invoice=locked,
            revision=number,
            number_display=shown_as,
            snapshot=revision_snapshot(locked),
            total=locked.total,
            tax_total=locked.tax_total,
            reason=" ".join(draft.reason.split()),
            journal_reversal=reversal,
            journal_post=entry,
            created_by=person,
        )
        revision.save()
        from numo9.documents.issued import freeze

        freeze("invoice", locked, revision=number, user=person)  # X-02-T24: same language
        previous.superseded_at = timezone.now()
        previous.save(update_fields=["superseded_at"])
        locked.current_revision = revision
        locked.journal_entry = entry
        locked.version += 1
        locked.save(update_fields=["current_revision", "journal_entry", "version"])
        from numo9.timesheets.billing_sync import sync_invoice

        sync_invoice(locked)  # J-03-T06: kept lines re-linked to this revision, removed released
        from numo9.inventory.sales_hooks import invoice_revised

        invoice_revised(locked, previous, revision, person)  # H-04: reverse old stock, issue new
        from numo9.inventory.sales_hooks import sales_facts

        sales_facts(locked)  # H-09: facts follow the current revision
        record_revision_event(
            revision,
            before=before,
            after=revision.snapshot,
            reason=draft.reason,
            journal_reversal=reversal,
            journal_post=entry,
            user=person,
            late_adjustment=late_adjustment_summary(revision) if late_adjustment else None,
        )
        emit_revised(locked, revision, previous)
        release_excess(locked, revision, person)  # paid > new total → customer credit (T09)
        from .invoice_status import refresh_status

        refresh_status(locked)  # the current revision's total against what is paid (D-05-T07)
        return revision


# ---- payment re-allocation (D-03b-T09) ----------------------------------------------------------


def release_excess(locked: Invoice, revision: Any, person: Any = None) -> Decimal:
    """Keep the invoice's allocations; when what covers it (payments, customer credits and credit
    notes applied) is more than the revision's total, release the excess, newest allocation
    first — never more than each allocation:

    - from a **payment**: the allocation is reduced (the old row kept, removed; a new one with
      what stays) and the excess becomes a ``CustomerCredit`` of the customer (source
      ``revision``, linked to the payment and the revision) — paid 1,130.00, revised to
      1,017.00 → a credit of 113.00, applicable or refundable like an overpayment;
    - from a **customer credit** already used on the invoice: the allocation is reduced the same
      way and the credit simply has the excess back;
    - from a **credit note** (applied last, released last): the application is reduced and the
      note has it back (Partially applied again).

    Nothing moves in the general ledger: the revision's journals already brought AR to the new
    total, and the money stays a credit balance of the customer on AR. Call it in the revision's
    transaction with the invoice row locked. Returns the amount released."""
    from django.utils import timezone

    from numo9.currencies.conversion import to_base
    from numo9.currencies.rates import quantize_rate
    from numo9.orgsettings.locks import local_date

    from .allocations import CENT, ZERO, credited
    from .credit_notes import refresh_note_status
    from .fx import rate_of
    from .models import (
        CreditApplication,
        CreditNote,
        CreditSource,
        CustomerCredit,
        PaymentAllocation,
    )

    covered = Decimal(locked.amount_paid).quantize(CENT) + credited(locked)
    excess = covered - Decimal(revision.total).quantize(CENT)
    if excess <= ZERO:
        return ZERO
    released = excess
    now = timezone.now()
    today = local_date(locked.organisation, now)
    allocations = (
        PaymentAllocation._base_manager.select_for_update()
        .filter(invoice_id=locked.pk, reversed_at__isnull=True)
        .order_by("-date", "-pk")
    )
    last: tuple[Any, Any, Decimal, Decimal | None] | None = None
    for allocation in allocations:
        if excess <= ZERO:
            break
        take = min(excess, Decimal(allocation.amount))
        allocation.reversed_at = now
        allocation.save(update_fields=["reversed_at"])
        # R-02-T08: a foreign invoice — the released part leaves at the invoice's rate; what
        # stays keeps the rest of the CAD relieved and the realised gain or loss already posted
        # (the payment's journal is untouched: realised FX stays intact).
        released_base: Decimal | None = None
        if allocation.base_amount is not None:
            released_base = (
                Decimal(allocation.base_amount)
                if take == Decimal(allocation.amount)
                else to_base(take, rate_of(locked))
            )
        kept: Any = None
        if allocation.amount > take:
            kept = PaymentAllocation(
                organisation=allocation.organisation,
                payment=allocation.payment,
                credit=allocation.credit,
                invoice=locked,
                amount=Decimal(allocation.amount) - take,
                date=allocation.date,
                created_by=allocation.created_by,
                base_amount=None
                if released_base is None
                else Decimal(allocation.base_amount or 0) - released_base,
                realised_fx=allocation.realised_fx,
                fx_entry=allocation.fx_entry,
            )
            kept.save()
        moved: Any = None
        if allocation.payment_id is not None:
            moved = CustomerCredit(
                organisation=locked.organisation,
                contact_id=locked.contact_id,
                source=CreditSource.REVISION,
                payment_id=allocation.payment_id,
                revision=revision,
                date=max(today, allocation.date),
                amount=take,
                currency=locked.currency,
                # R-02-T08: it sits on AR at the CAD it relieved (the invoice's rate)
                exchange_rate=rate_of(locked)
                if released_base is None
                else quantize_rate(released_base / take),
            )
            moved.save()
        locked.amount_paid = Decimal(locked.amount_paid) - take
        excess -= take
        last = (kept, moved, take, released_base)
    locked.save(update_fields=["amount_paid"])
    if excess <= ZERO and last is not None:
        _true_up(locked, *last)
    applications = (
        CreditApplication._base_manager.select_for_update()
        .filter(invoice_id=locked.pk, reversed_at__isnull=True)
        .order_by("-date", "-pk")
    )
    for application in applications:
        if excess <= ZERO:
            break
        take = min(excess, Decimal(application.amount))
        application.reversed_at = now
        application.save(update_fields=["reversed_at"])
        if application.amount > take:
            CreditApplication(
                organisation=application.organisation,
                credit_note_id=application.credit_note_id,
                invoice=locked,
                amount=Decimal(application.amount) - take,
                date=application.date,
                created_by=application.created_by,
            ).save()
        note = CreditNote._base_manager.select_for_update().get(pk=application.credit_note_id)
        note.amount_applied = Decimal(note.amount_applied) - take
        note.save(update_fields=["amount_applied", "updated_at"])
        refresh_note_status(note)
        excess -= take
    return released


def _true_up(locked: Invoice, kept: Any, moved: Any, take: Decimal, released: Any) -> None:
    """R-02-T08: the excess is released and the invoice is covered exactly — it must carry no
    CAD either. The cents its released part rounded away move from what stays allocated to the
    customer credit (the CAD on AR doesn't change: it was only split between the two)."""
    if released is None or kept is None:
        return
    from numo9.currencies.conversion import to_base
    from numo9.currencies.rates import quantize_rate

    from .fx import rate_of, relieved

    diff = relieved(locked) - to_base(Decimal(locked.total), rate_of(locked))
    if not diff:
        return
    kept.base_amount = Decimal(kept.base_amount) - diff
    kept.save(update_fields=["base_amount"])
    if moved is not None:
        moved.exchange_rate = quantize_rate((Decimal(released) + diff) / take)
        moved.save(update_fields=["exchange_rate", "updated_at"])


#: The public event of a saved revision (W-01 webhooks, the mobile app).
REVISED_EVENT = "invoice.revised"


def emit_revised(invoice: Invoice, revision: Any, previous: Any) -> Any:
    """Store ``invoice.revised`` in the outbox (D-03b-T17) — in the revision's transaction, once
    per revision (its public id is the key): a rolled-back revision leaves no event."""
    from numo9.jobs.outbox import emit

    def journal(entry: Any) -> str | None:
        return str(entry.public_id) if entry is not None else None

    return emit(
        invoice.organisation,
        REVISED_EVENT,
        key=f"{REVISED_EVENT}:{revision.public_id}",
        aggregate=("sales.invoice", str(invoice.public_id)),
        payload={
            "invoice": str(invoice.public_id),
            "number": invoice.number,
            "revision": revision.revision,
            "revision_id": str(revision.public_id),
            "number_display": revision.number_display,
            "supersedes": previous.number_display or invoice.number,
            "contact": str(invoice.contact.public_id),
            "currency": invoice.currency,
            "date": invoice.date.isoformat(),
            "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
            "total": f"{revision.total:.2f}",
            "tax_total": f"{revision.tax_total:.2f}",
            "previous_total": f"{previous.total:.2f}",
            "reason": revision.reason,
            "journal_reversal": journal(revision.journal_reversal),
            "journal_post": journal(revision.journal_post),
        },
    )
