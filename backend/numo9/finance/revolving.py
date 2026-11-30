"""Revolving line of credit (FN-01-T09): draws and repayments as loan events, posted once.

A loan with ``is_revolving`` (the default for the *line of credit* type in the editor) has no
disbursement: its ``principal`` is the **credit limit**, and money moves as ``LoanEvent`` rows:

- ``record_draw(loan, amount, date, account=…)`` — Dr the bank / Cr the loan's liability account:
  the balance owed goes **up**; refused beyond the credit limit (the message names the limit,
  the balance and what is still available);
- ``record_repayment(loan, amount, date, account=…)`` — Dr the loan account / Cr the bank: the
  balance goes **down**; refused above the balance owed.

Each event is posted through ``post_journal()`` (type bank, source ``finance.loan_event``) and
keeps its journal; audited ``finance.loan.drawn`` / ``finance.loan.repaid``. ``balance_on(loan,
day)`` is the balance owed at the end of a day from the events — the daily balance FN-02 charges
interest on when ``daily_balance_basis`` is set (actual/365, ADR-0010 §1).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .disbursement import _base_currency, _person, _refuse
from .models import CLOSED_STATUSES, Loan, LoanEvent, LoanEventKind

SOURCE_TYPE = "finance.loan_event"
ZERO = Decimal("0.00")


def _money(value: Decimal) -> str:
    from numo9.ledger.validation import format_amount

    return format_amount(value)


def balance_on(loan: Loan, day: dt.date | None = None) -> Decimal:
    """The balance owed at the end of ``day`` (all events when None) — draws minus repayments."""
    with org_context(loan.organisation):
        events = LoanEvent.objects.filter(loan=loan, deleted_at__isnull=True)
        if day is not None:
            events = events.filter(date__lte=day)
        return sum((e.signed_amount for e in events), ZERO)


def record_draw(
    loan: Loan,
    amount: Decimal,
    date: dt.date,
    *,
    account: Any = None,
    memo: str = "",
    user: Any = None,
) -> LoanEvent:
    return _record(loan, LoanEventKind.DRAW, amount, date, account, memo, user)


def record_repayment(
    loan: Loan,
    amount: Decimal,
    date: dt.date,
    *,
    account: Any = None,
    memo: str = "",
    user: Any = None,
) -> LoanEvent:
    return _record(loan, LoanEventKind.REPAYMENT, amount, date, account, memo, user)


def _record(
    loan: Loan, kind: str, amount: Decimal, date: dt.date, account: Any, memo: str, user: Any
) -> LoanEvent:
    from numo9.audit import service as audit
    from numo9.ledger.models import JournalType
    from numo9.ledger.renumber import acting_as
    from numo9.ledger.services import post_journal
    from numo9.ledger.validation import JournalSpec, LineSpec
    from numo9.orgsettings.models import LockModule

    person = _person(user)
    organisation = loan.organisation
    amount = Decimal(str(amount)).quantize(Decimal("0.01"))
    with org_context(organisation), transaction.atomic(), acting_as(person):
        locked = Loan._base_manager.select_for_update().get(pk=loan.pk)
        if not locked.is_revolving:
            raise _refuse(
                _(
                    "%(loan)s isn't a revolving line of credit: record its disbursement and "
                    "payments instead of draws."
                ),
                "finance.loan.not_revolving",
                loan=locked.label,
            )
        if locked.status in CLOSED_STATUSES:
            raise _refuse(
                _("%(loan)s is %(status)s: no more draws or repayments."),
                "finance.loan.closed",
                loan=locked.label,
                status=str(locked.get_status_display()).lower(),
            )
        if locked.loan_account_id is None:
            raise _refuse(
                _("%(loan)s has no loan account yet. Confirm its accounts first."),
                "finance.loan.accounts_missing",
                loan=locked.label,
            )
        if locked.currency != _base_currency(organisation):
            raise _refuse(
                _("%(loan)s is in %(currency)s: foreign-currency posting comes with R-02."),
                "finance.loan.foreign_currency",
                loan=locked.label,
                currency=locked.currency,
            )
        if amount <= 0:
            raise _refuse(_("Enter an amount above zero."), "finance.loan.event_amount")
        account = account or locked.bank_account
        if account is None or account.organisation_id != organisation.pk or not account.is_bank:
            raise _refuse(
                _("Choose the bank account the money comes from or goes to."),
                "finance.loan.event_account",
            )
        owed = balance_on(locked)
        if kind == LoanEventKind.DRAW and owed + amount > locked.principal:
            raise _refuse(
                _(
                    "Drawing %(amount)s would take %(loan)s to %(after)s, above its limit of "
                    "%(limit)s. You can draw up to %(available)s."
                ),
                "finance.loan.over_limit",
                amount=_money(amount),
                loan=locked.label,
                after=_money(owed + amount),
                limit=_money(locked.principal),
                available=_money(max(locked.principal - owed, ZERO)),
            )
        if kind == LoanEventKind.REPAYMENT and amount > owed:
            raise _refuse(
                _(
                    "%(loan)s owes %(owed)s: a repayment of %(amount)s is more than that. Enter "
                    "%(owed)s or less."
                ),
                "finance.loan.over_repaid",
                loan=locked.label,
                owed=_money(owed),
                amount=_money(amount),
            )
        draw = kind == LoanEventKind.DRAW
        description = (_("Draw — %(loan)s") if draw else _("Repayment — %(loan)s")) % {
            "loan": locked.label
        }
        contact = locked.contact if locked.contact_id is not None else None
        bank_line = LineSpec(
            account=account,
            debit=amount if draw else ZERO,
            credit=ZERO if draw else amount,
            description=description,
        )
        loan_line = LineSpec(
            account=locked.loan_account,
            debit=ZERO if draw else amount,
            credit=amount if draw else ZERO,
            contact=contact,
            description=description,
        )
        event = LoanEvent(
            organisation=organisation,
            loan=locked,
            kind=kind,
            date=date,
            amount=amount,
            account=account,
            memo=memo.strip(),
            created_by=person,
        )
        event.save()
        event.entry = post_journal(
            JournalSpec(
                date=date,
                type=JournalType.BANK,
                narration=description,
                source_type=SOURCE_TYPE,
                source_id=str(event.public_id),
                lines=[bank_line, loan_line] if draw else [loan_line, bank_line],
            ),
            organisation=organisation,
            user=person,
            module=LockModule.BANK,
        )
        event.save(update_fields=["entry", "updated_at"])
        audit.record(
            "finance.loan.drawn" if draw else "finance.loan.repaid",
            obj=locked,
            meta={
                "amount": f"{amount:.2f}",
                "date": date.isoformat(),
                "journal": event.entry.number,
            },
            actor=person,
        )
        return event
