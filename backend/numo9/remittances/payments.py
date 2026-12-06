"""Paying a remittance (N-07-T09 hook for G-09, N-07-T10 manual record).

``mark_paid(remittance, confirmation, bank_account, *, amount=None, paid_on=None, user=None,
method="g09", idempotency_key="")`` → ``PaymentResult(payment, journal, created)`` — the hook
Numo9's tax payments (G-09, Phase 4) call once the CRA confirms a payment, and the manual
record-payment flow uses meanwhile (``record_payment``). In one transaction under a row lock on
the remittance:

1. **idempotent** — a payment with the same confirmation (or the same idempotency key) already
   recorded on the remittance is returned with ``created = False``: nothing is posted again (a
   retried webhook, a double click). The database backs it up (unique per remittance and
   confirmation, and per organisation and key);
2. **checks** — a confirmation / reference is required (``remittances.payment.confirmation``);
   the bank account is one of the organisation's (``remittances.payment.bank_account``); there is
   a balance to pay (``remittances.payment.nothing_to_pay``) and the amount — the balance by
   default — is above 0 and not more than it (``remittances.payment.amount``);
3. **journal** — through the C-02 posting engine, dated the payment date (the organisation's
   today by default), type *payment*, journal category Payroll (posted by the payroll process),
   lock module Payroll, source ``remittances.payment`` + the payment's public id: **Dr each
   liability** (CPP payable for CPP + CPP2, EI payable, income tax withheld — the accounts the pay
   runs credited, ``numo9.payroll.glmap``; a Revenu Québec remittance, N-07-T06: QPP payable for
   QPP + QPP2, QPIP payable, Québec tax withheld, EHT payable for the Health Services Fund) /
   **Cr the bank account**. The amount is split over
   the liabilities by what is still owed to each (``allocation``, earlier payments deducted; a
   part payment pro rata, the rounding cent on the largest);
4. **remittance** — ``paid_amount`` increased, status synced (paid when nothing is left —
   N-07-T08 audit event and deadline hooks), and an audit event
   ``remittances.remittance.payment_recorded`` (method, confirmation, amount, bank, journal).

``record_payment(remittance, reference=…, paid_on=…, bank_account=…, user=…)`` (N-07-T10) — the
manual flow until G-09: a person (signed in — ``remittances.payment.person``) records a payment
made in their bank or CRA My Business Account with its reference, date (not in the future —
``remittances.payment.future``; not before the period starts — ``remittances.payment.early``) and
bank account; it is ``mark_paid`` with ``method = manual`` (same journal, idempotency per
reference, audit with the person). When the payment takes the bank below zero the ledger's
negative-cash policy applies (F-07: a warning needs ``override_reason``).

Paid **only** after the G-09 confirmation or a person's manual record with a reference (N-07
business rule); both are audited with who did it.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.ledger.models import JournalCategory, JournalEntry, JournalType
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.orgsettings.models import LockModule
from numo9.tenancy.context import org_context

from .models import (
    PaymentMethod,
    Remittance,
    RemittanceError,
    RemittancePayment,
)
from .status import sync

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
SOURCE_TYPE = "remittances.payment"
CALLER = "payroll"  # the Payroll journal category is posted by the payroll process (C-03)

#: Remittance components → the GL purpose of the liability they were credited to (N-02 mapping).
PURPOSES: dict[str, str] = {
    "cpp_employee": "cpp_payable",
    "cpp_employer": "cpp_payable",
    "cpp2_employee": "cpp_payable",
    "cpp2_employer": "cpp_payable",
    "ei_employee": "ei_payable",
    "ei_employer": "ei_payable",
    "income_tax": "income_tax_payable",
}
#: The same for a Revenu Québec remittance (N-07-T06; the HSF posts to EHT payable — glmap).
RQ_PURPOSES: dict[str, str] = {
    "qpp_employee": "qpp_payable",
    "qpp_employer": "qpp_payable",
    "qpp2_employee": "qpp_payable",
    "qpp2_employer": "qpp_payable",
    "qpip_employee": "qpip_payable",
    "qpip_employer": "qpip_payable",
    "quebec_tax": "quebec_tax_payable",
    "hsf": "eht_payable",
}
PURPOSES_BY_AGENCY: dict[str, dict[str, str]] = {"cra": PURPOSES, "rq": RQ_PURPOSES}


@dataclass(frozen=True)
class PaymentResult:
    payment: RemittancePayment
    journal: JournalEntry
    created: bool


def _refuse(field: str, message: str, code: str, **params: Any) -> RemittanceError:
    return RemittanceError({field: [RemittanceError(message, code=code, params=params or None)]})


def owed_by_purpose(remittance: Remittance) -> dict[str, Decimal]:
    """What is still owed to each liability: the components minus earlier payments' split."""
    purposes = PURPOSES_BY_AGENCY[remittance.agency]
    owed: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for component, purpose in purposes.items():
        owed[purpose] += Decimal(getattr(remittance, component))
    for split in RemittancePayment.objects.filter(
        remittance=remittance, deleted_at__isnull=True
    ).values_list("allocation", flat=True):
        for purpose, value in (split or {}).items():
            owed[purpose] -= Decimal(value)
    return {purpose: owed[purpose] for purpose in dict.fromkeys(purposes.values())}


def allocate(owed: dict[str, Decimal], amount: Decimal) -> dict[str, Decimal]:
    """Split ``amount`` over the liabilities: everything owed when it pays the balance, else pro
    rata of what is owed (positive amounts), the rounding difference on the largest share."""
    total = sum(owed.values(), ZERO)
    if amount == total:
        return {purpose: value for purpose, value in owed.items() if value}
    positive = {purpose: value for purpose, value in owed.items() if value > 0}
    base = sum(positive.values(), ZERO)
    split = {
        purpose: (amount * value / base).quantize(CENT, rounding=ROUND_HALF_UP)
        for purpose, value in positive.items()
    }
    largest = max(split, key=lambda purpose: split[purpose])
    split[largest] += amount - sum(split.values(), ZERO)
    return {purpose: value for purpose, value in split.items() if value}


def _existing(remittance: Remittance, confirmation: str, key: str) -> RemittancePayment | None:
    found: RemittancePayment | None = (
        RemittancePayment.objects.filter(
            remittance=remittance, confirmation=confirmation, deleted_at__isnull=True
        )
        .select_related("journal")
        .first()
    )
    if found is None and key:
        found = (
            RemittancePayment.objects.filter(idempotency_key=key).select_related("journal").first()
        )
    return found


def _bank(organisation: Any, bank_account: Any) -> Any:
    from numo9.banking.models import BankAccount

    found = (
        BankAccount.objects.filter(pk=getattr(bank_account, "pk", bank_account))
        .select_related("gl_account")
        .first()
        if bank_account is not None
        else None
    )
    if found is None or found.organisation_id != organisation.pk or found.deleted_at is not None:
        raise _refuse(
            "bank_account",
            _("Choose one of this organisation's bank accounts."),
            "remittances.payment.bank_account",
        )
    return found


def build_spec(
    remittance: Remittance,
    split: dict[str, Decimal],
    bank: Any,
    amount: Decimal,
    paid_on: dt.date,
    confirmation: str,
    payment_id: uuid.UUID,
) -> JournalSpec:
    from numo9.payroll import glmap
    from numo9.payroll.models import GLPurpose

    period = f"{remittance.period_start.isoformat()} – {remittance.period_end.isoformat()}"
    account_label = remittance.registration.display_number
    lines: list[LineSpec] = []
    for purpose, value in split.items():
        lines.append(
            LineSpec(
                account=glmap.account_for(remittance.organisation, purpose),
                debit=value if value > 0 else ZERO,
                credit=-value if value < 0 else ZERO,
                description=_("%(liability)s · remittance %(period)s")
                % {"liability": GLPurpose(purpose).label, "period": period},
            )
        )
    lines.append(
        LineSpec(
            account=bank.gl_account,
            credit=amount,
            description=(
                _("Source deductions paid to Revenu Québec · %(account)s")
                if remittance.agency == "rq"
                else _("Source deductions paid to the CRA · %(account)s")
            )
            % {"account": account_label},
        )
    )
    return JournalSpec(
        date=paid_on,
        lines=tuple(lines),
        type=JournalType.PAYMENT,
        journal_type=JournalCategory.PAYROLL,
        narration=_("Remittance %(period)s · RP %(account)s · confirmation %(confirmation)s")
        % {"period": period, "account": account_label, "confirmation": confirmation},
        source_type=SOURCE_TYPE,
        source_id=str(payment_id),
    )


def mark_paid(
    remittance: Remittance,
    confirmation: str,
    bank_account: Any,
    *,
    amount: Decimal | None = None,
    paid_on: dt.date | None = None,
    user: Any = None,
    method: str = PaymentMethod.G09,
    idempotency_key: str = "",
    override_reason: str = "",
) -> PaymentResult:
    """Record a payment of ``remittance`` and post its journal, once (module docstring)."""
    from numo9.audit.service import record
    from numo9.contacts.models import organisation_today
    from numo9.ledger.services import post_journal

    person = user if getattr(user, "is_authenticated", False) else None
    organisation = remittance.organisation
    text = " ".join((confirmation or "").split())[:100]
    key = (idempotency_key or "").strip()[:120]
    with org_context(organisation), transaction.atomic():
        current: Remittance = (
            Remittance.objects.select_for_update()
            .select_related("registration", "organisation")
            .get(pk=remittance.pk)
        )
        if not text:
            raise _refuse(
                "confirmation",
                _("Enter the CRA confirmation number or your payment reference."),
                "remittances.payment.confirmation",
            )
        found = _existing(current, text, key)
        if found is not None:
            return PaymentResult(found, found.journal, False)
        if method not in PaymentMethod.values:
            raise ValueError(f"unknown payment method {method!r}")
        bank = _bank(organisation, bank_account)
        balance = current.balance
        if balance <= 0:
            raise _refuse(
                "amount",
                _("%(remittance)s has nothing left to pay."),
                "remittances.payment.nothing_to_pay",
                remittance=str(current),
            )
        value = balance if amount is None else Decimal(amount).quantize(CENT)
        if value <= 0 or value > balance:
            raise _refuse(
                "amount",
                _("Pay more than 0.00 and at most the balance of %(balance)s."),
                "remittances.payment.amount",
                balance=f"{balance:.2f}",
            )
        day = paid_on or organisation_today(organisation)
        split = allocate(owed_by_purpose(current), value)
        payment_id = uuid.uuid4()
        entry = post_journal(
            build_spec(current, split, bank, value, day, text, payment_id),
            organisation=organisation,
            user=person,
            module=LockModule.PAYROLL,
            caller=CALLER,
            override_reason=override_reason,
        )
        payment = RemittancePayment(
            organisation=organisation,
            public_id=payment_id,
            remittance=current,
            method=method,
            confirmation=text,
            bank_account=bank,
            amount=value,
            paid_on=day,
            journal=entry,
            allocation={purpose: f"{v:.2f}" for purpose, v in split.items()},
            idempotency_key=key,
            created_by=person,
        )
        payment.save()
        current.paid_amount = Decimal(current.paid_amount) + value
        current.save(update_fields=["paid_amount", "updated_at"])
        record(
            "remittances.remittance.payment_recorded",
            obj=current,
            changes={
                "paid_amount": [
                    f"{Decimal(current.paid_amount) - value:.2f}",
                    f"{Decimal(current.paid_amount):.2f}",
                ]
            },
            meta={
                "method": method,
                "confirmation": text,
                "amount": f"{value:.2f}",
                "paid_on": day.isoformat(),
                "bank_account": str(bank.display_name),
                "journal": entry.number,
            },
            actor=person,
        )
        sync(current, actor=person)
        return PaymentResult(payment, entry, True)


def record_payment(
    remittance: Remittance,
    *,
    reference: str,
    paid_on: dt.date | None,
    bank_account: Any,
    user: Any,
    amount: Decimal | None = None,
    idempotency_key: str = "",
    override_reason: str = "",
) -> PaymentResult:
    """A person records a payment made outside Numo9 (module docstring, N-07-T10)."""
    from numo9.contacts.models import organisation_today

    if not getattr(user, "is_authenticated", False):
        raise _refuse(
            "user",
            _("Sign in to record a payment: it is recorded with your name."),
            "remittances.payment.person",
        )
    if paid_on is None:
        raise _refuse(
            "paid_on", _("Enter the date the payment was made."), "remittances.payment.date"
        )
    today = organisation_today(remittance.organisation)
    if paid_on > today:
        raise _refuse(
            "paid_on",
            _("Record a payment once it is made: %(date)s is in the future."),
            "remittances.payment.future",
            date=paid_on.isoformat(),
        )
    if paid_on < remittance.period_start:
        raise _refuse(
            "paid_on",
            _("The payment date is before the remitting period starts (%(start)s)."),
            "remittances.payment.early",
            start=remittance.period_start.isoformat(),
        )
    return mark_paid(
        remittance,
        reference,
        bank_account,
        amount=amount,
        paid_on=paid_on,
        user=user,
        method=PaymentMethod.MANUAL,
        idempotency_key=idempotency_key,
        override_reason=override_reason,
    )
