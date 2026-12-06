"""Receiving payments, customer credits and refunds (D-05-T03, T04, T06).

``receive_payment(contact, bank_account, date, amount, user, allocations=None, reference="")``
— in one transaction: record the ``CustomerPayment``, allocate it — the plan given, or
**auto-allocate** oldest due first when ``allocations`` is ``None`` (the D-05-T02 rules: each
allocation ≤ the open balance of the invoice's current revision, the plan ≤ the payment) — keep
what is left as a ``CustomerCredit`` (an **overpayment** when part of the payment paid invoices,
a **prepayment** when none did, D-05-T04) and post it (D-05-T03)::

    Dr the bank account's GL account           amount
    Cr Accounts receivable (customer)          each allocation, one line per invoice
    Cr Accounts receivable (customer credit)   what is left, the customer credit leg

so AR for the customer decreases by **exactly the payment** (the invoices' share and the credit
together). The customer credit is a credit balance of the customer on the AR control account
(AR control = Σ open current revisions − unapplied credits, D-05-T12), on its own journal line.
Both lock dates apply (D-05-T03): the **bank** lock date (the money moves in a bank account) and
the **AR** lock date (the posting engine's module, with the GL lock and closed periods); either
refuses the payment naming the lock (409 ``lock.violation``) and nothing is written.

``apply_credit(credit, invoice, amount, user, date=None)`` — use a credit on an invoice later
(the allocation rules of D-05-T02: ≤ the invoice's open balance and ≤ what the credit has left).

``refund_credit(credit, bank_account, date, amount, user, reference="")`` — pay a credit back to
the customer (D-06-T05 has the credit note's refund): posts Dr accounts receivable (the
customer's credit) / Cr the bank account and records the ``CustomerCreditRefund``; the amount
can't be more than the credit has left (``sales.credit.over_refund``); the bank and AR lock
dates apply as for a payment.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.currencies.conversion import fx_account, reconcile
from numo9.ledger.models import Account, JournalType, LedgerError, SystemRole
from numo9.ledger.renumber import acting_as
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.orgsettings.locks import assert_not_locked
from numo9.orgsettings.models import LockModule
from numo9.tenancy.context import org_context

from . import fx
from .allocations import CENT, ZERO, Plan, allocate, auto_allocate, open_balance
from .current import current_number
from .models import (
    CreditSource,
    CustomerCredit,
    CustomerCreditRefund,
    CustomerPayment,
    Invoice,
    PaymentAllocation,
)

PAYMENT_SOURCE = "sales.payment"
REFUND_SOURCE = "sales.credit_refund"


class ReceiptRefused(LedgerError):
    """A payment, credit or refund the rules refuse (``code`` names the rule)."""


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def ar_account() -> Account:
    found = Account.objects.filter(system_role=SystemRole.AR).first()
    if found is None:
        raise ReceiptRefused(
            _("The organisation has no accounts receivable account: add it to the chart."),
            code="sales.payment.no_ar",
        )
    return found


def payment_lines(
    payment: CustomerPayment, made: list[PaymentAllocation], left: Decimal
) -> list[LineSpec]:
    """The payment's journal lines (module docstring): Dr bank / Dr Sales discounts given (the
    early-payment discounts, E-07-T05) / Cr AR per allocation (amount + discount) / Cr AR for the
    customer credit."""
    from numo9.documents.discount_posting import SALES, discount_lines

    if fx.foreign(payment):
        return foreign_payment_lines(payment, made, left)
    ar = ar_account()
    lines = [LineSpec(payment.bank_account.gl_account, debit=Decimal(payment.amount))]
    for allocation in made:
        lines.extend(
            discount_lines(allocation.invoice, Decimal(allocation.discount), SALES, payment.contact)
        )
    for allocation in made:
        number = current_number(allocation.invoice)
        lines.append(
            LineSpec(
                ar,
                credit=Decimal(allocation.amount) + Decimal(allocation.discount),
                contact=payment.contact,
                description=_("Invoice %(number)s") % {"number": number},
            )
        )
    if left > ZERO:
        lines.append(
            LineSpec(
                ar,
                credit=left,
                contact=payment.contact,
                description=_("Customer credit"),
            )
        )
    return lines


def foreign_payment_lines(
    payment: CustomerPayment, made: list[PaymentAllocation], left: Decimal
) -> list[LineSpec]:
    """R-02-T04 — a payment in a foreign currency, in CAD::

    Dr bank                     amount at the payment's rate      (USD amount)
    Dr Sales discounts given    the discounts at the payment's rate
    Cr AR (invoice)             the CAD each allocation relieves  (USD amount + discount)
    Cr AR (customer credit)     what is left at the payment's rate
    Cr/Dr FX gain or loss       Σ realised gains (−) losses (+) of the allocations
    Cr/Dr Rounding              conversion cents (R-02-T02)

    R-02-T05 — a **cross-currency** payment (a USD invoice paid into a CAD account,
    ``bank_amount`` set) debits the bank the CAD it received, through the currency's exchange
    clearing account (``banking.fx.clearing_account``), credited and debited the same CAD and
    USD in this journal so it nets to zero; the payment's rate is what the bank gave
    (``bank_amount / amount``)::

        Dr bank (CAD)               bank_amount
        Cr exchange clearing        bank_amount                       (USD −amount)
        Dr exchange clearing        bank_amount                       (USD amount)
    """
    from numo9.currencies.conversion import convert_each, foreign_line, rounding_account, to_base
    from numo9.documents.discount_posting import SALES, discount_lines

    rate, currency = fx.rate_of(payment), payment.currency.upper()
    organisation = payment.organisation
    ar = ar_account()
    bank_line = LineSpec(payment.bank_account.gl_account, debit=Decimal(payment.amount))
    money_in = [] if payment.bank_amount is not None else [bank_line]
    for allocation in made:
        money_in.extend(
            discount_lines(allocation.invoice, Decimal(allocation.discount), SALES, payment.contact)
        )
    if left > ZERO:
        money_in.append(
            LineSpec(ar, credit=left, contact=payment.contact, description=_("Customer credit"))
        )
    lines = convert_each(money_in, currency=currency, rate=rate)
    if payment.bank_amount is not None:  # R-02-T05: CAD in the bank, through clearing
        from numo9.banking.fx import clearing_account

        received = Decimal(payment.bank_amount)
        clearing = clearing_account(organisation, currency).gl_account
        lines[:0] = [
            LineSpec(payment.bank_account.gl_account, debit=received),
            foreign_line(LineSpec(clearing), -received, -Decimal(payment.amount), currency, rate),
            foreign_line(LineSpec(clearing), received, Decimal(payment.amount), currency, rate),
        ]
    realised = ZERO
    for allocation in made:
        settled = Decimal(allocation.amount) + Decimal(allocation.discount)
        relieved = Decimal(
            allocation.base_amount if allocation.base_amount is not None else to_base(settled, rate)
        )
        lines.append(
            foreign_line(
                LineSpec(
                    ar,
                    contact=payment.contact,
                    description=_("Invoice %(number)s")
                    % {"number": current_number(allocation.invoice)},
                ),
                -relieved,
                -settled,
                currency,
                fx.rate_of(allocation.invoice),
            )
        )
        realised += Decimal(allocation.realised_fx)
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


def already_discounted(invoice: Invoice) -> Decimal:
    from django.db.models import Sum

    total = PaymentAllocation._base_manager.filter(
        invoice_id=invoice.pk, reversed_at__isnull=True
    ).aggregate(total=Sum("discount"))["total"]
    return Decimal(total or 0).quantize(CENT)


def early_discount(invoice: Invoice, amount: Decimal, day: dt.date) -> Decimal:
    """The early-payment discount a payment of ``amount`` on ``day`` earns on ``invoice``
    (E-07-T05): its payment term's window and base, pro-rata for a part payment."""
    from numo9.documents.early_discount import document_terms, for_payment

    terms = document_terms(invoice)
    if terms is None:
        return ZERO
    earned = for_payment(
        terms,
        amount,
        day,
        open_balance=open_balance(invoice),
        already_discounted=already_discounted(invoice),
        document_date=invoice.date,
    )
    return Decimal(earned.discount).quantize(CENT)


def early_discounts(plan: Plan, day: dt.date) -> dict[int, Decimal]:
    """invoice pk → the discount its allocation earns (only those that earn one)."""
    found = {invoice.pk: early_discount(invoice, Decimal(amount), day) for invoice, amount in plan}
    return {pk: value for pk, value in found.items() if value > ZERO}


def discounted_plan(contact: Any, amount: Decimal, day: dt.date) -> Plan:
    """Auto-allocate (oldest due first) knowing the early-payment discounts: an invoice inside
    its window is settled by its discounted balance, so the money left goes to the next one."""
    left = Decimal(amount).quantize(CENT)
    plan: Plan = []
    for invoice, owed in auto_allocate(contact, Decimal("999999999999.99")):
        if left <= ZERO:
            break
        full = early_discount(invoice, max(owed - _full_left(invoice), CENT), day)
        take = min(left, owed - full)
        if take > ZERO:
            plan.append((invoice, take))
            left -= take
    return plan


def _full_left(invoice: Invoice) -> Decimal:
    """The discount still unclaimed on the invoice (0 outside its window)."""
    from numo9.documents.early_discount import document_terms

    terms = document_terms(invoice)
    if terms is None:
        return ZERO
    return max(terms.full_discount - already_discounted(invoice), ZERO)


def receive_payment(
    contact: Any,
    bank_account: Any,
    date: dt.date,
    amount: Decimal,
    user: Any = None,
    *,
    allocations: Plan | None = None,
    reference: str = "",
    exchange_rate: Decimal | None = None,
    currency: str = "",
    bank_amount: Decimal | None = None,
) -> CustomerPayment:
    """Record, post, allocate and keep the rest as a credit (module docstring). R-02-T04: the
    payment is in its bank account's currency; a foreign one converts at ``exchange_rate`` or
    the rate of its date, and posts the realised exchange gain or loss of its allocations.
    R-02-T05: ``currency`` other than the bank account's (whose currency must then be the base)
    is a cross-currency payment: ``amount`` in ``currency``, ``bank_amount`` what the bank
    account received (by default ``amount`` at the rate of the date)."""
    person = _person(user)
    value = Decimal(amount).quantize(CENT)
    if value <= ZERO:
        raise ReceiptRefused(
            _("A payment received is more than zero."), code="sales.payment.not_positive"
        )
    organisation = contact.organisation
    with org_context(organisation), transaction.atomic(), acting_as(person):
        # D-05-T03: the money moves in a bank account — its lock date applies as well as the AR
        # lock the posting engine checks (``module=AR`` below, with the GL lock).
        assert_not_locked(organisation, LockModule.BANK, date, person)
        payment = CustomerPayment(
            organisation=organisation,
            contact=contact,
            bank_account=bank_account,
            date=date,
            amount=value,
            currency=(currency or getattr(bank_account, "currency", "CAD") or "CAD").upper(),
            reference=" ".join((reference or "").split()),
            created_by=person,
        )
        cross = payment.currency != (getattr(bank_account, "currency", "") or "CAD").upper()
        # a cross-currency payment's rate is what the bank gave when its CAD is known
        known = Decimal("1") if cross and bank_amount else None
        payment.exchange_rate = _payment_rate(payment, exchange_rate or known)
        _cross_currency(payment, bank_amount)
        payment.save()
        plan = discounted_plan(contact, value, date) if allocations is None else allocations
        discounts = early_discounts(plan, date)
        made = (
            allocate(payment, plan, person, date=date, discounts=discounts, post_fx=False)
            if plan
            else []
        )
        left = payment.unallocated
        payment.journal_entry = post_journal(
            JournalSpec(
                date=date,
                type=JournalType.PAYMENT,
                narration=_("Payment from %(contact)s") % {"contact": contact.display_name},
                source_type=PAYMENT_SOURCE,
                source_id=str(payment.public_id),
                lines=payment_lines(payment, made, left),
            ),
            organisation=organisation,
            user=person,
            module=LockModule.AR,
        )
        payment.save(update_fields=["journal_entry"])
        for allocation in made:
            if allocation.realised_fx:  # posted in the payment's journal (R-02-T04)
                allocation.fx_entry = payment.journal_entry
                allocation.save(update_fields=["fx_entry"])
        if left > ZERO:
            CustomerCredit(
                organisation=organisation,
                contact=contact,
                source=CreditSource.OVERPAYMENT if made else CreditSource.PREPAYMENT,
                payment=payment,
                date=date,
                amount=left,
                currency=payment.currency,
                exchange_rate=payment.exchange_rate,
            ).save()
        from numo9.public_api.events import payment_received

        payment_received(payment, made)  # W-01-T21: webhook event, in the payment's transaction
        return payment


def _cross_currency(payment: CustomerPayment, bank_amount: Decimal | None) -> None:
    """R-02-T05: a payment in another currency than its bank account's — the bank account is
    in the base currency; what it received is ``bank_amount`` (by default the amount at the
    payment's rate) and the payment's rate becomes ``bank_amount / amount``."""
    from numo9.currencies.conversion import to_base
    from numo9.currencies.rates import base_currency, quantize_rate

    held = (getattr(payment.bank_account, "currency", "") or "CAD").upper()
    if held == payment.currency:
        return
    if held != base_currency(payment.organisation):
        raise ReceiptRefused(
            _(
                "%(bank)s holds %(held)s: a payment in %(currency)s goes into a %(currency)s "
                "account or one in the base currency."
            )
            % {"bank": payment.bank_account, "held": held, "currency": payment.currency},
            code="sales.payment.currency_mismatch",
        )
    received = (
        Decimal(bank_amount).quantize(CENT)
        if bank_amount
        else to_base(Decimal(payment.amount), payment.exchange_rate)
    )
    if received <= ZERO:
        raise ReceiptRefused(
            _("What the bank account received is more than zero."),
            code="sales.payment.not_positive",
        )
    payment.bank_amount = received
    payment.exchange_rate = quantize_rate(received / Decimal(payment.amount))


def _payment_rate(payment: CustomerPayment, requested: Decimal | None) -> Decimal:
    """The payment's rate: 1 in the base currency; the rate given; else its date's (R-01)."""
    from numo9.currencies.rates import RateMissing, resolve_rate

    if not fx.foreign(payment):
        return Decimal("1")
    if requested:
        return Decimal(requested)
    try:
        return resolve_rate(payment.organisation, payment.currency, payment.date).rate
    except RateMissing as error:
        raise ReceiptRefused(" ".join(error.messages), code="currencies.rate.missing") from None


def apply_credit(
    credit: CustomerCredit,
    invoice: Invoice,
    amount: Decimal,
    user: Any = None,
    *,
    date: dt.date | None = None,
) -> PaymentAllocation:
    """Use a customer credit on an invoice (module docstring)."""
    (made,) = allocate(credit, [(invoice, Decimal(amount))], user, date=date)
    return made


def refund_credit(
    credit: CustomerCredit,
    bank_account: Any,
    date: dt.date,
    amount: Decimal,
    user: Any = None,
    *,
    reference: str = "",
    override_reason: str = "",
) -> CustomerCreditRefund:
    """Pay a customer credit back to the customer (module docstring)."""
    person = _person(user)
    value = Decimal(amount).quantize(CENT)
    with org_context(credit.organisation), transaction.atomic(), acting_as(person):
        assert_not_locked(credit.organisation, LockModule.BANK, date, person)
        locked = CustomerCredit._base_manager.select_for_update().get(pk=credit.pk)
        left = locked.remaining
        if value <= ZERO or value > left:
            raise ReceiptRefused(
                _("Refund between 0.01 and %(left)s: what the credit has left.")
                % {"left": f"{left:.2f}"},
                code="sales.credit.over_refund",
                params={"left": f"{left:.2f}"},
            )
        refund = CustomerCreditRefund(
            organisation=locked.organisation,
            credit=locked,
            bank_account=bank_account,
            date=date,
            amount=value,
            reference=" ".join((reference or "").split()),
            created_by=person,
        )
        refund.save()
        lines = [
            LineSpec(ar_account(), debit=value, contact=locked.contact),
            LineSpec(bank_account.gl_account, credit=value),
        ]
        if fx.foreign(locked):  # R-02: at the CAD the credit carried; the difference realised
            from numo9.currencies.conversion import refund_rate, settlement_lines

            def refused(message: str, code: str) -> ReceiptRefused:
                return ReceiptRefused(message, code=code)

            lines = settlement_lines(
                control=ar_account(),
                contact=locked.contact,
                money=bank_account.gl_account,
                currency=locked.currency,
                value=value,
                carried_rate=fx.rate_of(locked),
                money_rate=refund_rate(
                    locked.organisation, locked.currency, bank_account, date, refused
                ),
                money_out=True,
                organisation=locked.organisation,
                description=_("Customer credit"),
            )
        entry = post_journal(
            JournalSpec(
                date=date,
                type=JournalType.PAYMENT,
                narration=_("Refund to %(contact)s") % {"contact": locked.contact.display_name},
                source_type=REFUND_SOURCE,
                source_id=str(refund.public_id),
                lines=lines,
            ),
            organisation=locked.organisation,
            user=person,
            module=LockModule.AR,
            override_reason=override_reason,  # a refund overdrawing the bank (F-07 cash control)
        )
        refund.journal_entry = entry
        refund.save(update_fields=["journal_entry"])
        locked.amount_refunded = Decimal(locked.amount_refunded) + value
        locked.save(update_fields=["amount_refunded"])
        from numo9.public_api.events import credit_refunded

        credit_refunded(refund)  # W-01-T21: ``payment.refunded``, in the refund's transaction
        return refund
