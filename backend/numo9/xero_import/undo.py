"""Undo a batch before it is finalised (T-01-T48): every record the import made is reversed or
removed through its own service, its ExternalRefs removed, the batch ``undone``.

``undo_batch(batch, user=…, reason=…)`` — refused once the batch is finalised
(``xero_import.undo.finalised``: from then on corrections are made in the books) or when it isn't
active. In **one transaction** and one audit batch ("Xero import undone", with the reason), newest
first so nothing is left pointing at something gone:

1. bank transactions and transfers → voided (F-01 ``void_bank_transaction`` / ``void_transfer``:
   their journals reversed);
2. manual journals → reversed (C-02 ``reverse``);
3. bill payments → voided (E-06 ``void_payment``); customer payments → deleted (D-05
   ``delete_payment``: reversed, allocations and the credit they left undone); credit note
   applications → removed (D-06 ``unapply_credit_note``);
4. credit notes and supplier credits → their journal reversed (C-02) and marked void, as an
   invoice void does (D-06 / E-03 have no void of their own); invoices and bills → voided
   (D-03a ``void``, E-02 ``void``); drafts → deleted;
5. the opening balances → the opening journal reversed; the conversion back to a draft, its
   opening documents and lines removed (C-05 ``remove_opening_document`` / ``remove_line``) and the
   session removed;
6. items' opening stock → reversed (H-04 movement reversal, which posts nothing either); payroll
   YTD openings, fixed assets the import made → removed; items, contacts, bank accounts and
   accounts **the import created** (their creation event carries this batch) → removed when
   nothing else uses them, archived otherwise; records that existed before the import and were
   only linked are left as they are;
7. the batch's ExternalRefs → deleted; the batch → ``undone`` with what was done
   (``stats["undo"]``), so the organisation may start another import.

Reversed entries stay in the ledger with their reversals (posted journals are never deleted):
the trial balance is back to what it was before the import, and so are the live records.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.audit.batch import audit_batch
from numo9.audit.models import AuditEvent
from numo9.ledger.renumber import acting_as

from .models import BatchStatus, ExternalRef, ImportBatch


class UndoRefused(ValidationError):
    pass


def created_ids(batch: ImportBatch) -> set[str]:
    """Public ids of the records whose creation this batch's import recorded."""
    return set(
        AuditEvent.objects.filter(
            organisation=batch.organisation,
            meta__import_batch=str(batch.public_id),
            action__endswith=".created",
        ).values_list("object_id", flat=True)
    )


def _targets(batch: ImportBatch) -> dict[str, list[Any]]:
    found: dict[str, list[Any]] = defaultdict(list)
    for ref in ExternalRef.objects.filter(batch=batch).select_related("target_ct"):
        model = ref.target_ct.model_class()
        if model is None:
            continue
        record = model._base_manager.filter(public_id=ref.target_id).first()
        if record is not None and record not in found[ref.external_type]:
            found[ref.external_type].append(record)
    return found


def _void_credit(note: Any, user: Any, reason: str) -> None:
    from numo9.ledger.services import reverse

    if note.status == "void":
        return
    if note.journal_entry_id is not None and note.journal_entry.status == "posted":
        note.void_entry = reverse(
            note.journal_entry,
            narration=_("Undo of the Xero import: %(why)s") % {"why": reason},
            user=user,
        )
    if note.status == "draft":
        note.soft_delete()
        return
    note.status = "void"
    note.voided_at = timezone.now()
    note.save()


def _reopen_conversion(session: Any, user: Any, reason: str) -> None:
    """Back to a draft — its opening journal reversed — then emptied and removed (C-05)."""
    from numo9.conversion.documents import remove_opening_document
    from numo9.conversion.models import ConversionLine, OpeningDocument
    from numo9.conversion.services import remove_line
    from numo9.ledger.services import reverse

    if session.opening_entry_id is not None and session.opening_entry.status == "posted":
        reverse(
            session.opening_entry,
            narration=_("Undo of the Xero import: %(why)s") % {"why": reason},
            user=user,
        )
    session.status = "draft"
    session.save()
    for link in OpeningDocument.objects.filter(session=session, deleted_at__isnull=True):
        remove_opening_document(link)
    for line in ConversionLine.objects.filter(session=session, deleted_at__isnull=True):
        remove_line(session, line.account)
    session.soft_delete()


def _remove_or_archive(record: Any, counts: Counter[str], name: str) -> None:
    """Remove the record; one still in use (voided documents, reversed lines) is archived. A
    system account (AR, AP, GST/HST…) the import created stays: the ledger keeps one per role
    and its reversed history — at a zero balance (``…_system_kept``)."""
    if getattr(record, "system_role", ""):
        counts[f"{name}_system_kept"] += 1
        return
    try:
        with transaction.atomic():
            record.soft_delete()
        counts[f"{name}_removed"] += 1
        return
    except ValidationError:
        pass  # in use: archived instead
    try:
        with transaction.atomic():
            archive = getattr(record, "archive", None)
            if name == "accounts":
                from numo9.ledger.archive import archive_account

                archive_account(record)  # C-01's rules (balance zero, not a system account…)
            elif callable(archive):
                archive()
            else:
                record.status = "archived"
                record.save()
        counts[f"{name}_archived"] += 1
    except ValidationError:
        counts[f"{name}_kept"] += 1


def undo_batch(batch: ImportBatch, *, user: Any = None, reason: str = "") -> dict[str, Any]:
    from numo9.banking.lifecycle import archive_bank_account, delete_bank_account
    from numo9.banking.transactions import void_bank_transaction
    from numo9.banking.transfers import void_transfer
    from numo9.conversion.models import ConversionSession
    from numo9.inventory.models import StockMovement
    from numo9.inventory.movements import MovementService
    from numo9.ledger.services import reverse
    from numo9.purchases.bill_payments import void_payment
    from numo9.purchases.bill_posting import void as void_bill
    from numo9.sales.credit_notes import unapply_credit_note
    from numo9.sales.models import CreditApplication
    from numo9.sales.payment_changes import delete_payment
    from numo9.sales.posting import void as void_invoice

    from .loaders.stock_assets import OPENING_SOURCE

    if batch.status == BatchStatus.FINALISED:
        raise UndoRefused(
            _("This import is finalised: correct the books with journals instead of undoing it."),
            code="xero_import.undo.finalised",
        )
    if not batch.is_active:
        raise UndoRefused(_("This import is already closed."), code="xero_import.undo.closed")
    why = " ".join((reason or "").split()) or str(_("Undo of the Xero import"))
    created = created_ids(batch)
    counts: Counter[str] = Counter()
    with (
        transaction.atomic(),
        acting_as(user),
        audit_batch(
            _("Xero import undone"),
            organisation=batch.organisation,
            meta={"import_batch": str(batch.public_id), "reason": why},
        ),
    ):
        made = _targets(batch)
        for record in made["bank_line"]:
            if record.status != "voided":
                (
                    void_transfer
                    if type(record).__name__ == "BankTransfer"
                    else void_bank_transaction
                )(record, user=user)
                counts["bank_lines_voided"] += 1
        for entry in made["manual_journal"]:
            if entry.status == "posted":
                reverse(
                    entry, narration=_("Undo of the Xero import: %(why)s") % {"why": why}, user=user
                )
                counts["journals_reversed"] += 1
        from numo9.purchases.models import BillPayment

        # One Xero payment may have paid several bills: every payment of the bills it imported.
        bills = [*made["bill"], *made["opening_bill"]]
        for payment in BillPayment._base_manager.filter(
            organisation=batch.organisation, bill__in=bills
        ).order_by("-pk"):
            if payment.status != "void":
                void_payment(payment, user, reason=why)
                counts["bill_payments_voided"] += 1
        for payment in made["receivable_payment"]:
            if payment.status != "void":
                delete_payment(payment, user, reason=why)
                counts["payments_deleted"] += 1
        notes = made["sales_credit_note"]
        for application in CreditApplication._base_manager.filter(
            credit_note__in=notes, reversed_at__isnull=True
        ):
            unapply_credit_note(application, user)
        for note in [*notes, *made["supplier_credit"]]:
            _void_credit(note, user, why)
            counts["credits_voided"] += 1
        for invoice in made["sales_invoice"]:
            if invoice.status == "draft":
                invoice.soft_delete()
            elif invoice.status != "void":
                void_invoice(invoice, user, reason=why)
            counts["invoices_voided"] += 1
        for bill in made["bill"]:
            if bill.status == "draft":
                bill.soft_delete()
            elif bill.status != "void":
                void_bill(bill, user, reason=why)
            counts["bills_voided"] += 1
        sessions = {line.session_id for line in made["opening_balance"]}
        session = (
            ConversionSession._base_manager.filter(
                pk__in=sessions, organisation=batch.organisation
            ).first()
            or ConversionSession._base_manager.filter(
                opening_entry__in=made["opening_journal"]
            ).first()
        )
        if session is not None and session.deleted_at is None:
            _reopen_conversion(session, user, why)
            counts["opening_removed"] += 1
        for movement in StockMovement.objects.filter(
            source_type=OPENING_SOURCE, source_id__startswith=f"{batch.public_id}:"
        ):
            if not StockMovement.objects.filter(reversal_of=movement).exists():
                MovementService.reverse(
                    [movement], date=batch.conversion_date, reason=why, user=user
                )
                counts["opening_stock_reversed"] += 1
        for opening in made["payroll_ytd"]:
            opening.soft_delete()
            counts["payroll_ytd_removed"] += 1
        for asset in made["asset"]:
            if str(asset.public_id) in created:
                _remove_or_archive(asset, counts, "assets")
        for item in made["item"]:
            if str(item.public_id) in created:
                _remove_or_archive(item, counts, "items")
        for bank in made["bank_account"]:
            if str(bank.public_id) in created:
                try:
                    with transaction.atomic():
                        delete_bank_account(bank, actor=user)
                    counts["bank_accounts_removed"] += 1
                except Exception:  # noqa: BLE001 - it has (voided) transactions
                    archive_bank_account(bank, actor=user)
                    counts["bank_accounts_archived"] += 1
        for contact in made["contact"]:
            if str(contact.public_id) in created:
                _remove_or_archive(contact, counts, "contacts")
        for account in made["account"]:
            if str(account.public_id) in created and account.deleted_at is None:
                _remove_or_archive(account, counts, "accounts")
        removed = ExternalRef.objects.filter(batch=batch).delete()[0]
        summary = {
            "undone_at": timezone.now().isoformat(),
            "reason": why,
            "counts": dict(counts),
            "refs_removed": removed,
        }
        batch.stats = {**batch.stats, "undo": summary}
        batch.status = BatchStatus.UNDONE
        batch.save(update_fields=["stats", "status", "updated_at"])
    return summary
