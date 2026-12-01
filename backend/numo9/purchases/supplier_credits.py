"""Supplier credit posting (E-03-T05): the bill's journal on the other side.

``supplier_credit_preview(credit)`` — the D-01 posting preview of the credit's lines as a
``supplier_credit``: **Dr Accounts payable** (the supplier), **Cr** each line's expense or asset
account (net + the non-claimable tax), **Cr** the ITC / ITR control accounts for the claimable
tax — the input tax credit reverses in the period of the credit's date. The same claimable rules
as a bill (E-02-T04): the account's and tax code's restrictions, nothing claimable when the
organisation isn't registered for GST/HST on the date.

``approve(credit, user)`` — one transaction: lock, refuse what can't be approved (not a draft; a
line without an account; a total of zero or below; a credited bill of another supplier or not
posted), store the server's figures and post through the posting engine (AP lock date, closed
periods, every journal rule) with the credit as its source.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.audit import service as audit
from numo9.currencies.conversion import fix_rate_or_refuse, preview_rate
from numo9.documents.posting import Preview, preview, result_for
from numo9.ledger.models import Account, JournalType, LedgerError, SystemRole
from numo9.ledger.renumber import acting_as
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.orgsettings.models import LockModule
from numo9.tenancy.context import org_context

from .bills import preview_lines
from .models import (
    Bill,
    BillStatus,
    SupplierCredit,
    SupplierCreditApplication,
    SupplierCreditRefund,
    SupplierCreditStatus,
)

SOURCE_TYPE = "purchases.supplier_credit"
REFUND_SOURCE = "purchases.supplier_credit_refund"
KIND = "supplier_credit"
ZERO = Decimal("0.00")
CENT = Decimal("0.01")
POSTED_BILL = frozenset({BillStatus.AWAITING_PAYMENT, BillStatus.PARTIALLY_PAID, BillStatus.PAID})
#: Bills that can still be owed money (a credit can be applied to them).
OPEN_BILL = (BillStatus.AWAITING_PAYMENT, BillStatus.PARTIALLY_PAID)
#: Credits that have something left to use.
USABLE = (SupplierCreditStatus.APPROVED, SupplierCreditStatus.PARTIALLY_APPLIED)

Plan = list[tuple[Bill, Decimal]]


class SupplierCreditRefused(LedgerError):
    """A supplier credit action the rules refuse (``code`` names the rule)."""


def _refuse(message: str, code: str, **params: Any) -> SupplierCreditRefused:
    return SupplierCreditRefused(message, code=code, params=params or None)


def store_figures(credit: SupplierCredit, result: Any) -> None:
    """The calculator's figures on the header and each line (server-authoritative)."""
    lines = list(credit.lines.order_by("position", "pk"))
    for line, figures in zip(lines, result.lines, strict=True):
        line.net = figures.exclusive
        line.tax_amount = figures.tax
        line.amount = figures.net
        line.save(update_fields=["net", "tax_amount", "amount", "updated_at"])
    credit.subtotal = result.subtotal
    credit.discount_total = result.discount_total
    credit.tax_total = result.tax_total
    credit.total = result.total


def supplier_credit_preview(credit: SupplierCredit) -> Preview:
    with org_context(credit.organisation):
        return preview(
            KIND,
            credit.date,
            preview_lines(credit),
            tax_mode=credit.tax_mode,
            discount_type=credit.discount_type,
            discount_value=credit.discount_value,
            contact=credit.contact,
            currency=credit.currency,
            exchange_rate=preview_rate(credit),  # R-02-T03
        )


def recalculate(credit: SupplierCredit) -> SupplierCredit:
    with org_context(credit.organisation), transaction.atomic():
        result = result_for(
            KIND,
            preview_lines(credit),
            tax_mode=credit.tax_mode,
            discount_type=credit.discount_type,
            discount_value=credit.discount_value,
        )
        store_figures(credit, result)
        credit.save(
            update_fields=["subtotal", "discount_total", "tax_total", "total", "updated_at"]
        )
        return credit


def approve(credit: SupplierCredit, user: Any) -> SupplierCredit:
    person = user if getattr(user, "is_authenticated", False) else None
    with org_context(credit.organisation), transaction.atomic(), acting_as(person):
        locked = SupplierCredit._base_manager.select_for_update().get(pk=credit.pk)
        if locked.status != SupplierCreditStatus.DRAFT:
            raise _refuse(
                _("This supplier credit is already %(status)s."),
                "purchases.supplier_credit.not_draft",
                status=str(SupplierCreditStatus(locked.status).label).lower(),
            )
        bill = locked.bill
        if bill is not None and (
            bill.contact_id != locked.contact_id or bill.status not in POSTED_BILL
        ):
            raise _refuse(
                _("A supplier credit can credit only an approved bill of the same supplier."),
                "purchases.supplier_credit.bill_mismatch",
            )
        fix_rate_or_refuse(locked, _refuse)  # R-02-T03
        shown = supplier_credit_preview(locked)
        if not shown.complete:
            raise _refuse(
                _("Every line with an amount needs an account before the credit is approved."),
                "purchases.supplier_credit.incomplete",
            )
        if shown.result.total <= ZERO:
            raise _refuse(
                _("A supplier credit's total must be more than zero."),
                "purchases.supplier_credit.total_not_positive",
            )
        store_figures(locked, shown.result)
        reference = locked.supplier_reference or str(locked.public_id)[:8]
        entry = post_journal(
            shown.spec(
                source_type=SOURCE_TYPE,
                source_id=str(locked.public_id),
                narration=_("Supplier credit %(reference)s — %(contact)s")
                % {"reference": reference, "contact": locked.contact.display_name},
            ),
            organisation=locked.organisation,
            user=person,
            module=LockModule.AP,
        )
        locked.status = SupplierCreditStatus.APPROVED
        locked.journal_entry = entry
        locked.approved_by = person
        locked.approved_at = timezone.now()
        locked.version += 1
        locked.save()
        return locked


# ---- apply to bills and refund (E-03-T06) -------------------------------------------------------


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def _money(value: Any) -> Decimal:
    return Decimal(value or 0).quantize(CENT)


def bill_status(bill: Bill) -> str:
    """The payment status of a posted bill from what is paid and credited: nothing owed →
    **Paid**; something paid or credited → **Partially paid**; else **Awaiting payment**."""
    if bill.status not in POSTED_BILL:
        return str(bill.status)
    if _money(bill.amount_due) <= ZERO:
        return BillStatus.PAID
    if _money(bill.amount_paid) + _money(bill.amount_credited) > ZERO:
        return BillStatus.PARTIALLY_PAID
    return BillStatus.AWAITING_PAYMENT


def credit_status(credit: SupplierCredit) -> str:
    """Approved → Partially applied → Applied as the credit is used (a void credit stays void)."""
    if credit.status not in (*USABLE, SupplierCreditStatus.APPLIED):
        return str(credit.status)
    if _money(credit.remaining) <= ZERO:
        return SupplierCreditStatus.APPLIED
    if _money(credit.amount_applied) + _money(credit.amount_refunded) > ZERO:
        return SupplierCreditStatus.PARTIALLY_APPLIED
    return SupplierCreditStatus.APPROVED


def _usable(credit: SupplierCredit) -> SupplierCredit:
    """The credit row, locked; refused unless it is approved with something left."""
    locked = SupplierCredit._base_manager.select_for_update().get(pk=credit.pk)
    if locked.status not in USABLE or _money(locked.remaining) <= ZERO:
        raise _refuse(
            _("Only an approved supplier credit with an amount left can be used."),
            "purchases.supplier_credit.not_usable",
            status=str(SupplierCreditStatus(locked.status).label).lower(),
        )
    return locked


def open_bills(credit: SupplierCredit) -> list[Bill]:
    """The supplier's bills a credit can be applied to: posted, owing money, oldest due first."""
    rows = Bill.objects.filter(
        contact_id=credit.contact_id, status__in=OPEN_BILL, deleted_at__isnull=True
    ).order_by("due_date", "date", "pk")
    return [bill for bill in rows if _money(bill.amount_due) > ZERO]


def apply_to_bills(
    credit: SupplierCredit,
    plan: Iterable[tuple[Bill, Decimal]],
    user: Any = None,
    *,
    date: dt.date | None = None,
) -> list[SupplierCreditApplication]:
    """Apply the credit to bills (module docstring); all or nothing."""
    person = _person(user)
    wanted = [(bill, _money(amount)) for bill, amount in plan]
    with org_context(credit.organisation), transaction.atomic(), acting_as(person):
        locked = _usable(credit)
        if not wanted:
            raise _refuse(
                _("Choose at least one bill to apply the credit to."),
                "purchases.supplier_credit.no_bills",
            )
        if any(amount <= ZERO for _bill, amount in wanted):
            raise _refuse(
                _("Each amount applied is more than zero."),
                "purchases.supplier_credit.not_positive",
            )
        if len({bill.pk for bill, _amount in wanted}) != len(wanted):
            raise _refuse(
                _("Each bill appears once in the plan."), "purchases.supplier_credit.repeated_bill"
            )
        total = sum((amount for _bill, amount in wanted), ZERO)
        left = _money(locked.remaining)
        if total > left:
            raise _refuse(
                _("That applies %(total)s, but the credit has only %(left)s left."),
                "purchases.supplier_credit.over_credit",
                total=f"{total:.2f}",
                left=f"{left:.2f}",
            )
        made: list[SupplierCreditApplication] = []
        for bill, amount in wanted:
            row = Bill._base_manager.select_for_update().get(pk=bill.pk)
            if row.contact_id != locked.contact_id:
                raise _refuse(
                    _("%(bill)s is another supplier's bill."),
                    "purchases.supplier_credit.wrong_supplier",
                    bill=str(row),
                )
            if row.status not in OPEN_BILL or row.deleted_at is not None:
                raise _refuse(
                    _("%(bill)s isn't an approved bill awaiting payment."),
                    "purchases.supplier_credit.bill_not_open",
                    bill=str(row),
                )
            owed = _money(row.amount_due)
            if amount > owed:
                raise _refuse(
                    _("%(bill)s has %(owed)s open: %(amount)s is more than it is owed."),
                    "purchases.supplier_credit.over_bill",
                    bill=str(row),
                    owed=f"{owed:.2f}",
                    amount=f"{amount:.2f}",
                )
            day = date or max(locked.date, row.date)
            if day < locked.date:
                raise _refuse(
                    _("A credit can't be applied before its own date (%(date)s)."),
                    "purchases.supplier_credit.before_credit",
                    date=locked.date.isoformat(),
                )
            application = SupplierCreditApplication(
                organisation=row.organisation,
                credit=locked,
                bill=row,
                amount=amount,
                date=day,
                created_by=person,
            )
            application.save()
            row.amount_credited = _money(row.amount_credited) + amount
            row.status = bill_status(row)
            row.version += 1
            row.save(update_fields=["amount_credited", "status", "version", "updated_at"])
            bill.amount_credited, bill.status = row.amount_credited, row.status
            made.append(application)
        locked.amount_applied = _money(locked.amount_applied) + total
        locked.status = credit_status(locked)
        locked.version += 1
        locked.save(update_fields=["amount_applied", "status", "version", "updated_at"])
        credit.amount_applied, credit.status = locked.amount_applied, locked.status
        audit.record(
            "purchases.supplier_credit.applied",
            obj=locked,
            meta={
                "total": f"{total:.2f}",
                "bills": [
                    {"bill": str(a.bill), "amount": f"{a.amount:.2f}", "date": a.date.isoformat()}
                    for a in made
                ],
            },
            actor=person,
        )
        return made


def _ap() -> Account:
    found = Account.objects.filter(system_role=SystemRole.AP).first()
    if found is None:
        raise _refuse(
            _("The organisation has no accounts payable account: add it to the chart."),
            "purchases.supplier_credit.no_ap",
        )
    return found


def refund(
    credit: SupplierCredit,
    bank_account: Any,
    date: dt.date,
    amount: Decimal,
    user: Any = None,
    *,
    reference: str = "",
) -> SupplierCreditRefund:
    """Money the supplier pays back, received into ``bank_account`` (module docstring)."""
    person = _person(user)
    value = _money(amount)
    with org_context(credit.organisation), transaction.atomic(), acting_as(person):
        locked = _usable(credit)
        left = _money(locked.remaining)
        if value <= ZERO or value > left:
            raise _refuse(
                _("Refund between 0.01 and %(left)s: what the credit has left."),
                "purchases.supplier_credit.over_refund",
                left=f"{left:.2f}",
            )
        if date < locked.date:
            raise _refuse(
                _("A credit can't be refunded before its own date (%(date)s)."),
                "purchases.supplier_credit.before_credit",
                date=locked.date.isoformat(),
            )
        row = SupplierCreditRefund(
            organisation=locked.organisation,
            credit=locked,
            bank_account=bank_account,
            date=date,
            amount=value,
            reference=" ".join((reference or "").split()),
            created_by=person,
        )
        row.save()
        supplier = locked.contact
        lines = [
            LineSpec(bank_account.gl_account, debit=value),
            LineSpec(_ap(), credit=value, contact=supplier),
        ]
        from numo9.currencies.conversion import document_is_foreign

        if document_is_foreign(locked):  # R-02: at the CAD the credit carried
            from numo9.currencies.conversion import refund_rate, settlement_lines

            lines = settlement_lines(
                control=_ap(),
                contact=supplier,
                money=bank_account.gl_account,
                currency=locked.currency,
                value=value,
                carried_rate=Decimal(locked.exchange_rate),
                money_rate=refund_rate(
                    locked.organisation, locked.currency, bank_account, date, _refuse
                ),
                money_out=False,
                organisation=locked.organisation,
            )
        entry = post_journal(
            JournalSpec(
                date=date,
                type=JournalType.PAYMENT,
                narration=_("Refund from %(contact)s") % {"contact": supplier.display_name},
                source_type=REFUND_SOURCE,
                source_id=str(row.public_id),
                lines=lines,
            ),
            organisation=locked.organisation,
            user=person,
            module=LockModule.AP,
        )
        row.journal_entry = entry
        row.save(update_fields=["journal_entry"])
        locked.amount_refunded = _money(locked.amount_refunded) + value
        locked.status = credit_status(locked)
        locked.version += 1
        locked.save(update_fields=["amount_refunded", "status", "version", "updated_at"])
        credit.amount_refunded, credit.status = locked.amount_refunded, locked.status
        return row
