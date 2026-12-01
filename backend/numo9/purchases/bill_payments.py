"""Bill payment posting and allocation (E-06-T02).

A ``BillPayment`` pays (part of) one bill: cash ``amount`` from a bank account plus the
early-payment ``discount`` taken (E-07), so it **settles** ``amount + discount`` of the bill.
Posting it goes through the posting engine (C-02 ``post_journal``: AP lock date, closed periods,
every journal rule, the F-07 cash guard on the bank line) — never a direct ledger write::

    Dr Accounts payable (supplier)            amount + discount   (what the bill is settled by)
    Cr the bank account's GL account          amount              (or the EFT clearing account)
    Cr Purchase discounts received            discount            (E-07; only when > 0)

so AP for the supplier decreases by exactly what the payment settles. The **bank** lock date
applies as well as the AP lock (the money moves in a bank account), like a payment received
(D-05-T03).

**Clearing.** An EFT batch may post to a *clearing* bank account (``PaymentBatch
.clearing_account``, defaulted from the bank account's originator settings, E-06-T03) until the
bank confirms the file: the payments credit the clearing account; ``confirm_batch`` then posts
one transfer, Dr clearing / Cr bank, for the batch total. Without a clearing account the
payments credit the bank account directly and confirming only records it.

**Allocation.** Posting allocates the payment to its bill under a row lock: refused when the
bill isn't posted and open (Awaiting payment / Partially paid), is another supplier's, or owes
less than the payment settles (``purchases.payment.over_bill``); ``bill.amount_paid`` grows by
what is settled and the bill's status follows (Partially paid → Paid, ``bill_status``).
``auto_allocate(supplier, amount)`` plans a lump sum over the supplier's open bills, oldest due
first.

- ``record_payment(bill, bank_account, date, amount, user, discount=, method=, reference=,
  batch=)`` — a pending payment (nothing posted; a batch's rows);
- ``post_payment(payment, user)`` — post and allocate one pending payment;
- ``pay_bill(bill, bank_account, date, amount, user, reference)`` — record and post in one go
  (a payment made on its own, and the bill payer the reconcile screen uses, F-05-T06);
- ``post_batch(batch, user)`` — post every pending payment of a batch, all or nothing, and set
  its total;
- ``confirm_batch(batch, user)`` — the bank confirmed the file: the clearing transfer, if any,
  and status Confirmed.

**Early-payment discount** (E-07): ``auto`` — worked out when the payment posts (the payment
term's window by the payment date); ``manual`` — a figure entered with the payment; and the
**overrides** (E-07-T06) ``override_discount(payment, mode, user, reason=, amount=)`` on a pending
payment: *apply* — take the discount even outside the window (the amount given, or what the term
still offers), *skip* — take none even inside it. An override needs a reason and is audited
(``purchases.bill_payment.discount_overridden``, with the discount before and after).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from numo9.audit import service as audit
from numo9.ledger.models import Account, JournalEntry, JournalType, LedgerError, SystemRole
from numo9.ledger.renumber import acting_as
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.orgsettings.locks import assert_not_locked
from numo9.orgsettings.models import LockModule
from numo9.tenancy.context import org_context

from .models import (
    Bill,
    BillPayment,
    BillPaymentStatus,
    BillStatus,
    DiscountSource,
    PaymentBatch,
    PaymentBatchStatus,
    PaymentMethod,
)
from .supplier_credits import bill_status

SOURCE_TYPE = "purchases.bill_payment"
CLEARING_SOURCE = "purchases.payment_batch"
ZERO = Decimal("0.00")
CENT = Decimal("0.01")
#: Bills a payment can be allocated to.
OPEN_BILL = (BillStatus.AWAITING_PAYMENT, BillStatus.PARTIALLY_PAID)
CLEARING_REASON = gettext_lazy("EFT payment in transit until the bank confirms the file")


class PaymentRefused(LedgerError):
    """A bill payment action the rules refuse (``code`` names the rule)."""


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def _money(value: Any) -> Decimal:
    return Decimal(value or 0).quantize(CENT)


def _refuse(message: str, code: str, **params: Any) -> PaymentRefused:
    return PaymentRefused(message, code=code, params=params or None)


def ap_account() -> Account:
    found = Account.objects.filter(system_role=SystemRole.AP).first()
    if found is None:
        raise _refuse(
            _("The organisation has no accounts payable account: add it to the chart."),
            "purchases.payment.no_ap",
        )
    return found


def open_bills(supplier: Any) -> list[Bill]:
    """The supplier's bills a payment can be allocated to: posted, owing money, oldest due
    first."""
    rows = Bill.objects.filter(
        contact_id=supplier.pk, status__in=OPEN_BILL, deleted_at__isnull=True
    ).order_by("due_date", "date", "pk")
    return [bill for bill in rows if _money(bill.amount_due) > ZERO]


def auto_allocate(supplier: Any, amount: Decimal) -> list[tuple[Bill, Decimal]]:
    """Spread ``amount`` over the supplier's open bills, oldest due first (module docstring)."""
    left = _money(amount)
    plan: list[tuple[Bill, Decimal]] = []
    for bill in open_bills(supplier):
        if left <= ZERO:
            break
        part = min(left, _money(bill.amount_due))
        plan.append((bill, part))
        left -= part
    return plan


def already_discounted(bill: Bill, *, excluding: Any = None) -> Decimal:
    """The early-payment discounts the bill's posted payments took."""
    rows = BillPayment._base_manager.filter(bill_id=bill.pk, status=BillPaymentStatus.POSTED)
    if excluding is not None:
        rows = rows.exclude(pk=excluding)
    return _money(rows.aggregate(total=models.Sum("discount"))["total"])


def auto_discount(bill: Bill, amount: Decimal, day: dt.date, *, excluding: Any = None) -> Decimal:
    """The discount a payment of ``amount`` on ``day`` earns on ``bill`` (E-07-T04): the payment
    term's window and base, pro-rata for a part payment (``documents.early_discount``)."""
    from numo9.documents.early_discount import document_terms, for_payment

    terms = document_terms(bill)
    if terms is None:
        return ZERO
    open_balance = _money(bill.amount_due)
    earned = for_payment(
        terms,
        amount,
        day,
        open_balance=open_balance,
        already_discounted=already_discounted(bill, excluding=excluding),
        document_date=bill.date,
    )
    return _money(earned.discount)


def record_payment(
    bill: Bill,
    bank_account: Any,
    date: dt.date,
    amount: Decimal,
    user: Any = None,
    *,
    discount: Decimal | None = None,
    method: str = PaymentMethod.BANK,
    reference: str = "",
    batch: PaymentBatch | None = None,
    bank_amount: Decimal | None = None,
) -> BillPayment:
    """A pending payment of ``bill`` (nothing posted). ``discount`` ``None`` (the default): the
    early-payment discount is worked out when the payment posts, from its date (E-07-T04); a
    figure: that discount, as entered."""
    value = _money(amount)
    taken = ZERO if discount is None else _money(discount)
    if value <= ZERO or taken < ZERO:
        raise _refuse(_("A bill payment is more than zero."), "purchases.payment.not_positive")
    with org_context(bill.organisation):
        payment = BillPayment(
            organisation=bill.organisation,
            bill=bill,
            batch=batch,
            contact=bill.contact,
            bank_account=bank_account,
            method=method,
            date=date,
            amount=value,
            discount=taken,
            discount_source=DiscountSource.AUTO if discount is None else DiscountSource.MANUAL,
            # R-02-T05: the bill's currency; a base-currency account may pay a foreign bill
            # (cross-currency: ``bank_amount`` is what left the account).
            currency=(bill.currency or "CAD").upper(),
            bank_amount=Decimal(bank_amount).quantize(CENT) if bank_amount else None,
            reference=" ".join((reference or "").split())[:100],
            created_by=_person(user),
        )
        payment.save()
        return payment


def _credit_account(payment: BillPayment) -> Any:
    """The bank (or clearing) account the payment's cash leaves from."""
    batch = payment.batch
    clearing = batch.clearing_account if batch is not None else None
    if clearing is not None:
        return clearing.gl_account
    return payment.bank_account.gl_account


def _in_transit(payment: BillPayment) -> bool:
    return payment.batch is not None and payment.batch.clearing_account_id is not None


def payment_lines(payment: BillPayment, bill: Bill) -> list[LineSpec]:
    """The payment's journal lines (module docstring; the discount's, with the tax-adjust
    option, are ``documents.discount_posting``'s)."""
    from numo9.documents.discount_posting import PURCHASE, discount_lines

    label = _("Bill %(number)s") % {"number": bill.number or bill.supplier_invoice_no}
    if payment.base_amount is not None:
        return foreign_payment_lines(payment, bill, label)
    return [
        LineSpec(ap_account(), debit=payment.settled, contact=payment.contact, description=label),
        LineSpec(_credit_account(payment), credit=Decimal(payment.amount), description=label),
        *discount_lines(bill, Decimal(payment.discount), PURCHASE, payment.contact),
    ]


def foreign_payment_lines(payment: BillPayment, bill: Bill, label: str) -> list[LineSpec]:
    """R-02-T04 — a foreign-currency bill payment in CAD: Dr AP the CAD it relieves (USD
    settled) / Cr bank the amount at the payment's rate / Cr Purchase discounts at that rate /
    Cr (gain) or Dr (loss) FX gain or loss / Rounding for conversion cents."""
    from numo9.currencies.conversion import (
        convert_each,
        foreign_line,
        fx_account,
        reconcile,
        rounding_account,
    )
    from numo9.documents.discount_posting import PURCHASE, discount_lines

    rate, currency = Decimal(payment.exchange_rate), payment.currency.upper()
    organisation = payment.organisation
    bank_line = LineSpec(
        _credit_account(payment), credit=Decimal(payment.amount), description=label
    )
    money_out = convert_each(
        [
            *([] if payment.bank_amount is not None else [bank_line]),
            *discount_lines(bill, Decimal(payment.discount), PURCHASE, payment.contact),
        ],
        currency=currency,
        rate=rate,
    )
    if payment.bank_amount is not None:  # R-02-T05: CAD out of the bank, through clearing
        from numo9.banking.fx import clearing_account

        paid = Decimal(payment.bank_amount)
        clearing = clearing_account(organisation, currency).gl_account
        money_out[:0] = [
            foreign_line(LineSpec(clearing), -paid, -Decimal(payment.amount), currency, rate),
            foreign_line(LineSpec(clearing), paid, Decimal(payment.amount), currency, rate),
            LineSpec(_credit_account(payment), credit=paid, description=label),
        ]
    lines = [
        foreign_line(
            LineSpec(ap_account(), contact=payment.contact, description=label),
            Decimal(payment.base_amount or 0),
            payment.settled,
            currency,
            Decimal(bill.exchange_rate),
        ),
        *money_out,
    ]
    realised = Decimal(payment.realised_fx)
    if realised:
        lines.append(
            LineSpec(
                fx_account(organisation),
                debit=ZERO if realised > 0 else -realised,
                credit=realised if realised > 0 else ZERO,
                description=_("Realised exchange gain or loss"),
            )
        )
    return reconcile(lines, rounding_account(organisation))


def relieved(bill: Bill) -> Decimal:
    """The CAD already taken off a foreign bill: its posted payments' and its supplier credits'
    (at the bill's rate)."""
    from numo9.currencies.conversion import to_base

    from .models import SupplierCreditApplication

    paid = BillPayment._base_manager.filter(
        bill_id=bill.pk, status=BillPaymentStatus.POSTED, base_amount__isnull=False
    ).aggregate(total=models.Sum("base_amount"))["total"]
    credited = sum(
        (
            to_base(Decimal(row.amount), Decimal(bill.exchange_rate))
            for row in SupplierCreditApplication._base_manager.filter(bill_id=bill.pk)
        ),
        ZERO,
    )
    return Decimal(paid or 0) + credited


def _exchange(payment: BillPayment, bill: Bill, owed: Decimal, settled: Decimal) -> None:
    """R-02-T04: a foreign bill's payment — same currency, its rate, the CAD it relieves and the
    realised gain or loss (paid less CAD than the payable carried: a gain)."""
    from numo9.currencies.conversion import document_is_foreign, to_base
    from numo9.currencies.rates import RateMissing, base_currency, quantize_rate, resolve_rate

    held = (getattr(payment.bank_account, "currency", "") or "CAD").upper()
    cross = held != (bill.currency or "").upper()
    if (bill.currency or "").upper() != (payment.currency or "").upper() or (
        cross and (held != base_currency(bill.organisation) or not document_is_foreign(bill))
    ):
        raise _refuse(
            _("%(bill)s is in %(currency)s: pay it from a %(currency)s account."),
            "purchases.payment.currency",
            bill=str(bill),
            currency=bill.currency,
        )
    if not document_is_foreign(bill):
        payment.exchange_rate, payment.base_amount, payment.realised_fx = Decimal(1), None, ZERO
        return
    if cross and payment.bank_amount:  # R-02-T05: the rate the bank gave
        payment.exchange_rate = quantize_rate(
            Decimal(payment.bank_amount) / Decimal(payment.amount)
        )
    elif Decimal(payment.exchange_rate or 1) == 1:
        try:
            payment.exchange_rate = resolve_rate(
                payment.organisation, payment.currency, payment.date
            ).rate
        except RateMissing as error:
            raise _refuse(" ".join(error.messages), "currencies.rate.missing") from None
    if cross and not payment.bank_amount:
        payment.bank_amount = to_base(Decimal(payment.amount), Decimal(payment.exchange_rate))
    if settled == owed:
        relief = to_base(Decimal(bill.total), Decimal(bill.exchange_rate)) - relieved(bill)
    else:
        relief = to_base(settled, Decimal(bill.exchange_rate))
    payment.base_amount = relief
    payment.realised_fx = relief - to_base(settled, Decimal(payment.exchange_rate))


def _allocate(payment: BillPayment) -> Bill:
    """Lock the bill and take what the payment settles off it (module docstring); an automatic
    discount is worked out here, on the payment's date (E-07-T04)."""
    bill = (
        Bill._base_manager.select_for_update(of=("self",))
        .select_related("terms")
        .get(pk=payment.bill_id)
    )
    if payment.discount_source == DiscountSource.AUTO and bill.status in OPEN_BILL:
        payment.discount = auto_discount(bill, Decimal(payment.amount), payment.date)
    if bill.contact_id != payment.contact_id:
        raise _refuse(
            _("%(bill)s is another supplier's bill."),
            "purchases.payment.wrong_supplier",
            bill=str(bill),
        )
    if bill.status not in OPEN_BILL or bill.deleted_at is not None:
        raise _refuse(
            _("%(bill)s isn't an approved bill awaiting payment."),
            "purchases.payment.bill_not_open",
            bill=str(bill),
        )
    owed, settled = _money(bill.amount_due), _money(payment.settled)
    if settled > owed:
        raise _refuse(
            _("%(bill)s has %(owed)s open: the payment settles %(amount)s."),
            "purchases.payment.over_bill",
            bill=str(bill),
            owed=f"{owed:.2f}",
            amount=f"{settled:.2f}",
        )
    if payment.date < bill.date:
        raise _refuse(
            _("A bill can't be paid before its own date (%(date)s)."),
            "purchases.payment.before_bill",
            date=bill.date.isoformat(),
        )
    _exchange(payment, bill, owed, settled)
    bill.amount_paid = _money(bill.amount_paid) + settled
    bill.status = bill_status(bill)
    bill.version += 1
    bill.save(update_fields=["amount_paid", "status", "version", "updated_at"])
    return bill


def post_payment(
    payment: BillPayment, user: Any = None, *, override_reason: str = ""
) -> BillPayment:
    """Post and allocate a pending payment (module docstring); all or nothing."""
    person = _person(user)
    organisation = payment.organisation
    with org_context(organisation), transaction.atomic(), acting_as(person):
        locked = BillPayment._base_manager.select_for_update().get(pk=payment.pk)
        if locked.status != BillPaymentStatus.PENDING:
            raise _refuse(
                _("This payment is already %(status)s."),
                "purchases.payment.not_pending",
                status=str(BillPaymentStatus(locked.status).label).lower(),
            )
        assert_not_locked(organisation, LockModule.BANK, locked.date, person)
        bill = _allocate(locked)
        if not override_reason and _in_transit(locked):
            # The clearing account holds EFT money in transit (credited until the bank confirms
            # the file): its negative balance is expected, recorded as the cash override.
            override_reason = str(CLEARING_REASON)
        entry = post_journal(
            JournalSpec(
                date=locked.date,
                type=JournalType.PAYMENT,
                narration=_("Payment to %(contact)s") % {"contact": locked.contact.display_name},
                source_type=SOURCE_TYPE,
                source_id=str(locked.public_id),
                lines=payment_lines(locked, bill),
            ),
            organisation=organisation,
            user=person,
            module=LockModule.AP,
            override_reason=override_reason,
        )
        locked.journal_entry = entry
        locked.status = BillPaymentStatus.POSTED
        locked.save(
            update_fields=[
                "journal_entry",
                "status",
                "discount",
                "exchange_rate",
                "base_amount",
                "realised_fx",
                "bank_amount",
                "updated_at",
            ]
        )
        payment.discount = locked.discount
        payment.journal_entry, payment.status = entry, locked.status
        audit.record(
            "purchases.bill_payment.posted",
            obj=locked,
            meta={
                "bill": str(bill),
                "amount": f"{locked.amount:.2f}",
                "discount": f"{locked.discount:.2f}",
            },
            actor=person,
        )
        return locked


def pay_bill(
    bill: Bill,
    bank_account: Any,
    date: dt.date,
    amount: Decimal,
    user: Any = None,
    reference: str = "",
    *,
    discount: Decimal | None = None,
    method: str = PaymentMethod.BANK,
    bank_amount: Decimal | None = None,
) -> BillPayment:
    """Record and post a payment of one bill in one transaction (``bank_amount``: what left a
    base-currency account paying a foreign bill, R-02-T05)."""
    with org_context(bill.organisation), transaction.atomic():
        payment = record_payment(
            bill,
            bank_account,
            date,
            amount,
            user,
            discount=discount,
            method=method,
            reference=reference,
            bank_amount=bank_amount,
        )
        return post_payment(payment, user)


def reconcile_payer(
    bill: Bill, bank_account: Any, date: dt.date, amount: Decimal, user: Any, reference: str
) -> JournalEntry:
    """The bill payer of the reconcile screen (``banking.reconciliation.find.BILL_PAYERS``)."""
    payment = pay_bill(bill, bank_account, date, amount, user, reference)
    assert payment.journal_entry is not None  # noqa: S101 — posted payments have one
    return payment.journal_entry


def _batch(batch: PaymentBatch, allowed: Iterable[str]) -> PaymentBatch:
    locked = PaymentBatch._base_manager.select_for_update().get(pk=batch.pk)
    if locked.status not in allowed:
        raise _refuse(
            _("This batch is %(status)s."),
            "purchases.batch.bad_status",
            status=str(PaymentBatchStatus(locked.status).label).lower(),
        )
    return locked


def post_batch(batch: PaymentBatch, user: Any = None) -> PaymentBatch:
    """Post every pending payment of the batch (all or nothing) and set its total."""
    person = _person(user)
    with org_context(batch.organisation), transaction.atomic(), acting_as(person):
        locked = _batch(batch, (PaymentBatchStatus.DRAFT,))
        pending = list(locked.payments.filter(status=BillPaymentStatus.PENDING).order_by("pk"))
        if not pending and not locked.payments.exclude(status=BillPaymentStatus.VOID).exists():
            raise _refuse(_("Add at least one bill to the batch."), "purchases.batch.empty")
        for row in pending:
            if row.bank_account_id != locked.bank_account_id or row.date != locked.payment_date:
                row.bank_account_id, row.date = locked.bank_account_id, locked.payment_date
                row.save(update_fields=["bank_account", "date", "updated_at"])
            post_payment(row, person)
        locked.recalculate()
        locked.save(update_fields=["total", "updated_at"])
        batch.total = locked.total
        return locked


def confirm_batch(batch: PaymentBatch, user: Any = None) -> PaymentBatch:
    """The bank confirmed the batch: post the clearing transfer (if any) and mark it Confirmed."""
    person = _person(user)
    with org_context(batch.organisation), transaction.atomic(), acting_as(person):
        locked = _batch(
            batch, (PaymentBatchStatus.DRAFT, PaymentBatchStatus.GENERATED, PaymentBatchStatus.SENT)
        )
        if locked.payments.filter(status=BillPaymentStatus.PENDING).exists():
            raise _refuse(
                _("Post the batch's payments before confirming it."), "purchases.batch.unposted"
            )
        locked.recalculate()
        clearing = locked.clearing_account
        if clearing is not None and locked.total > ZERO:
            when = timezone.localdate()
            day = max(locked.payment_date, when)
            assert_not_locked(locked.organisation, LockModule.BANK, day, person)
            locked.clearing_entry = post_journal(
                JournalSpec(
                    date=day,
                    type=JournalType.TRANSFER,
                    narration=_("Payment batch %(batch)s confirmed by the bank")
                    % {"batch": str(locked)},
                    source_type=CLEARING_SOURCE,
                    source_id=str(locked.public_id),
                    lines=[
                        LineSpec(clearing.gl_account, debit=locked.total),
                        LineSpec(locked.bank_account.gl_account, credit=locked.total),
                    ],
                ),
                organisation=locked.organisation,
                user=person,
                module=LockModule.AP,
            )
        previous = locked.status
        locked.status = PaymentBatchStatus.CONFIRMED
        locked.confirmed_at = timezone.now()
        locked.save()
        audit.record(
            "purchases.payment_batch.confirmed",
            obj=locked,
            changes={"status": [previous, locked.status]},
            meta={"total": f"{locked.total:.2f}"},
            actor=person,
        )
        batch.status = locked.status
        return locked


def void_payment(
    payment: BillPayment, user: Any = None, *, reason: str, date: dt.date | None = None
) -> BillPayment:
    """Void a payment (E-06-T08): a posted payment's journal is reversed (C-02 ``reverse``, on
    ``date`` — the payment's own date by default — through the AP lock date and closed periods)
    and what it settled goes back on the bill (Paid → Partially paid / Awaiting payment); a
    pending one is just voided. A reason is required; audited. The batch total follows."""
    from numo9.ledger.services import reverse

    person = _person(user)
    why = " ".join((reason or "").split())
    if not why:
        raise _refuse(_("Say why the payment is voided."), "purchases.payment.reason_required")
    with org_context(payment.organisation), transaction.atomic(), acting_as(person):
        locked = BillPayment._base_manager.select_for_update().get(pk=payment.pk)
        if locked.status == BillPaymentStatus.VOID:
            raise _refuse(_("This payment is already void."), "purchases.payment.already_void")
        previous = locked.status
        if locked.status == BillPaymentStatus.POSTED:
            assert locked.journal_entry is not None  # noqa: S101 — posted payments have one
            day = date or locked.date
            assert_not_locked(locked.organisation, LockModule.BANK, day, person)
            locked.void_entry = reverse(
                locked.journal_entry,
                date=day,
                narration=_("Void of payment to %(contact)s — %(reason)s")
                % {"contact": locked.contact.display_name, "reason": why[:200]},
                user=person,
                module=LockModule.AP,
            )
            bill = Bill._base_manager.select_for_update().get(pk=locked.bill_id)
            bill.amount_paid = max(_money(bill.amount_paid) - _money(locked.settled), ZERO)
            bill.status = bill_status(bill)  # a paid bill reopens
            bill.version += 1
            bill.save(update_fields=["amount_paid", "status", "version", "updated_at"])
        locked.status = BillPaymentStatus.VOID
        locked.voided_at = timezone.now()
        locked.void_reason = why[:500]
        locked.save(
            update_fields=["status", "void_entry", "voided_at", "void_reason", "updated_at"]
        )
        if locked.batch_id is not None:
            batch = PaymentBatch._base_manager.select_for_update().get(pk=locked.batch_id)
            batch.recalculate()
            batch.save(update_fields=["total", "updated_at"])
        audit.record(
            "purchases.bill_payment.voided",
            obj=locked,
            changes={"status": [previous, BillPaymentStatus.VOID]},
            meta={"bill": str(locked.bill), "amount": f"{locked.amount:.2f}", "reason": why},
            actor=person,
        )
        payment.status, payment.void_entry = locked.status, locked.void_entry
        return locked


APPLY = "apply"
SKIP = "skip"


def full_discount_left(bill: Bill) -> Decimal:
    """What the bill's payment term still offers as a discount, ignoring the window."""
    from numo9.documents.early_discount import document_terms

    terms = document_terms(bill)
    if terms is None:
        return ZERO
    return max(_money(terms.base_amount * terms.pct / 100) - already_discounted(bill), ZERO)


def override_discount(
    payment: BillPayment,
    mode: str,
    user: Any = None,
    *,
    reason: str,
    amount: Decimal | None = None,
) -> BillPayment:
    """Apply or skip the early-payment discount of a pending payment (module docstring)."""
    person = _person(user)
    why = " ".join((reason or "").split())
    if mode not in (APPLY, SKIP):
        raise _refuse(_("Choose to apply or skip the discount."), "purchases.discount.mode")
    if not why:
        raise _refuse(
            _("Say why the discount is applied or skipped."), "purchases.discount.reason_required"
        )
    with org_context(payment.organisation), transaction.atomic():
        locked = BillPayment._base_manager.select_for_update().get(pk=payment.pk)
        if locked.status != BillPaymentStatus.PENDING:
            raise _refuse(
                _("The discount of a posted payment can't be changed: void the payment instead."),
                "purchases.discount.posted",
            )
        before = (locked.discount_source, f"{locked.discount:.2f}")
        if mode == SKIP:
            locked.discount, locked.discount_source = ZERO, DiscountSource.SKIPPED
        else:
            value = full_discount_left(locked.bill) if amount is None else _money(amount)
            if value <= ZERO:
                raise _refuse(
                    _("Give the discount to apply: the bill's terms offer none."),
                    "purchases.discount.amount_required",
                )
            if value + _money(locked.amount) > _money(locked.bill.amount_due):
                raise _refuse(
                    _("With that discount the payment settles more than the bill owes."),
                    "purchases.payment.over_bill",
                )
            locked.discount, locked.discount_source = value, DiscountSource.APPLIED
        locked.discount_reason = why[:500]
        locked.save(update_fields=["discount", "discount_source", "discount_reason", "updated_at"])
        audit.record(
            "purchases.bill_payment.discount_overridden",
            obj=locked,
            changes={
                "discount_source": [before[0], locked.discount_source],
                "discount": [before[1], f"{locked.discount:.2f}"],
            },
            meta={"bill": str(locked.bill), "mode": mode, "reason": why},
            actor=person,
        )
        payment.discount, payment.discount_source = locked.discount, locked.discount_source
        payment.discount_reason = locked.discount_reason
        return locked
