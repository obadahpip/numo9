"""Existing-loan onboarding (FN-01-T08): a loan that started before Numo9, entered mid-life.

``onboard_existing(loan, balance=…, as_of=…, next_payment_date=…, remaining_payments=…)``
records what was still owed on a date and gets that balance into the books **once**:

- **before the conversion date** (the organisation has a C-05 conversion and ``as_of`` is earlier
  than its conversion date) — through the **conversion balances**:

  - a draft conversion gets (or has replaced) one conversion line on the loan's own account — a
    credit for a borrowed loan, a debit for a loan lent — with the lender as contact; the
    conversion's opening journal posts it when it is finalised (``opening_source =
    conversion``); nothing is posted now;
  - a finalised conversion is corrected with a **correcting opening journal** (C-05-T07, an
    adviser with a reason): the balance moves from ``offset_account`` — where the old books
    carried it (the template's 2700 Bank loan, a suspense account…) — to the loan's account
    (``opening_source = posted``, ``opening_entry`` = the correction);

- **on or after the conversion date** (or without a conversion) — posted like a disbursement on
  ``as_of`` through ``post_journal()``: Dr ``offset_account`` / Cr the loan account (lent:
  mirrored), ``opening_source = posted``; or ``link_entry`` — a posted entry that already holds
  it — is linked and nothing is posted (``opening_source = linked``).

Checks (plain-language, codes ``finance.loan.…``): the balance is above zero and not more than the
amount financed (plus capitalised fees); the balance date is on or after the disbursement; the
next payment is after the balance date; the payments left are at least one and not more than the
loan's number of payments; the loan has its account and no disbursement or opening yet.

The loan becomes ``is_existing`` with ``opening_balance``, ``opening_balance_date``,
``next_payment_date`` and ``remaining_payments`` — FN-02 generates the remaining schedule from
them. ``numo9.finance.balances.outstanding`` shows the remaining balance.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .disbursement import DisbursementRefused, _journal, _person, _refuse
from .models import CLOSED_STATUSES, FeeTreatment, Loan, OpeningSource

SOURCE_TYPE = "finance.loan"


def _money(value: Decimal) -> str:
    from numo9.ledger.validation import format_amount

    return format_amount(value)


def _date(value: dt.date) -> str:
    from django.utils import translation

    from numo9.documents.formatting import format_date

    return format_date(value, translation.get_language())


def _check(
    loan: Loan,
    balance: Decimal,
    as_of: dt.date,
    next_payment: dt.date | None,
    remaining: int | None,
) -> None:
    if loan.status in CLOSED_STATUSES:
        raise _refuse(
            _("%(loan)s is %(status)s: it can't be opened."),
            "finance.loan.closed",
            loan=loan.label,
            status=str(loan.get_status_display()).lower(),
        )
    if loan.loan_account_id is None:
        raise _refuse(
            _("%(loan)s has no loan account yet. Confirm its accounts first."),
            "finance.loan.accounts_missing",
            loan=loan.label,
        )
    if loan.disbursement_entry_id is not None or loan.opening_source:
        raise _refuse(
            _(
                "%(loan)s already has its balance in the books. An existing loan's opening "
                "balance is recorded once."
            ),
            "finance.loan.already_opened",
            loan=loan.label,
        )
    capitalised = sum(
        (
            f.amount
            for f in loan.fees.filter(deleted_at__isnull=True, treatment=FeeTreatment.CAPITALISE)
        ),
        Decimal("0.00"),
    )
    ceiling = loan.principal + capitalised
    if balance <= 0:
        raise _refuse(
            _("Enter the balance still owed, above zero. A loan with nothing owed is paid off."),
            "finance.loan.opening_balance_required",
        )
    if balance > ceiling:
        raise _refuse(
            _(
                "The balance owed (%(balance)s) is more than the amount financed (%(principal)s). "
                "Verify the balance on the lender's statement, or the loan amount."
            ),
            "finance.loan.opening_balance_too_high",
            balance=_money(balance),
            principal=_money(ceiling),
        )
    if loan.disbursement_date is not None and as_of < loan.disbursement_date:
        raise _refuse(
            _(
                "The balance date (%(as_of)s) is before the money was paid out (%(paid)s). "
                "Choose %(paid)s or later."
            ),
            "finance.loan.opening_before_disbursement",
            as_of=_date(as_of),
            paid=_date(loan.disbursement_date),
        )
    if next_payment is not None and next_payment <= as_of:
        raise _refuse(
            _(
                "The next payment (%(next)s) must come after the balance date (%(as_of)s): the "
                "balance is what was owed before that payment."
            ),
            "finance.loan.next_payment_before_balance",
            next=_date(next_payment),
            as_of=_date(as_of),
        )
    total = loan.number_of_payments
    if remaining is not None and (remaining < 1 or (total is not None and remaining > total)):
        raise _refuse(
            _("Payments left is from 1 to %(total)s (the loan's number of payments)."),
            "finance.loan.remaining_payments_range",
            total=str(total) if total is not None else "…",
        )


def _lines(loan: Loan, offset_account: Any, amount: Decimal, description: str) -> list[Any]:
    from numo9.ledger.validation import LineSpec

    contact = loan.contact if loan.contact_id is not None else None
    zero = Decimal(0)
    loan_line = LineSpec(
        account=loan.loan_account,
        debit=zero if loan.is_borrowed else amount,
        credit=amount if loan.is_borrowed else zero,
        contact=contact,
        description=description,
    )
    offset_line = LineSpec(
        account=offset_account,
        debit=amount if loan.is_borrowed else zero,
        credit=zero if loan.is_borrowed else amount,
        description=description,
    )
    return [offset_line, loan_line]


def onboard_existing(
    loan: Loan,
    *,
    balance: Decimal,
    as_of: dt.date,
    next_payment_date: dt.date | None = None,
    remaining_payments: int | None = None,
    offset_account: Any = None,
    link_entry: Any = None,
    reason: str = "",
    user: Any = None,
) -> Loan:
    """Record an existing loan's opening balance (module docstring); returns the loan."""
    from numo9.audit import service as audit
    from numo9.conversion.services import current_session

    person = _person(user)
    organisation = loan.organisation
    balance = Decimal(str(balance)).quantize(Decimal("0.01"))
    with org_context(organisation), transaction.atomic():
        locked = Loan._base_manager.select_for_update().get(pk=loan.pk)
        _check(locked, balance, as_of, next_payment_date, remaining_payments)
        description = _("Opening balance — %(loan)s") % {"loan": locked.label}
        session = current_session(organisation)
        entry = None
        if session is not None and as_of < session.conversion_date:
            if session.is_finalised:
                entry = _correct(session, locked, balance, offset_account, reason, person)
                source = OpeningSource.POSTED
            else:
                from numo9.conversion.services import set_line

                set_line(
                    session,
                    locked.loan_account,
                    debit=0 if locked.is_borrowed else balance,
                    credit=balance if locked.is_borrowed else 0,
                    description=description,
                    contact=locked.contact if locked.contact_id is not None else None,
                )
                source = OpeningSource.CONVERSION
        elif link_entry is not None:
            _check_link(locked, link_entry, balance)
            entry = link_entry
            source = OpeningSource.LINKED
        else:
            entry = _post(locked, balance, as_of, offset_account, description, person)
            source = OpeningSource.POSTED
        locked.is_existing = True
        locked.opening_balance = balance
        locked.opening_balance_date = as_of
        locked.next_payment_date = next_payment_date
        locked.remaining_payments = remaining_payments
        locked.opening_source = source
        locked.opening_entry = entry
        locked.save()
        audit.record(
            "finance.loan.opened",
            obj=locked,
            meta={
                "balance": f"{balance:.2f}",
                "as_of": as_of.isoformat(),
                "source": source,
                "journal": entry.number if entry is not None else None,
            },
            actor=person,
        )
        return locked


def _require_offset(loan: Loan, offset_account: Any) -> Any:
    if offset_account is None:
        raise _refuse(
            _(
                "Choose the account that holds %(loan)s's balance today (for example the bank "
                "loan or suspense account it was recorded in), or link the entry that already "
                "records it."
            ),
            "finance.loan.offset_account_required",
            loan=loan.label,
        )
    if offset_account.organisation_id != loan.organisation_id:
        raise _refuse(_("Choose an account of this organisation."), "finance.loan.account")
    if offset_account.pk == loan.loan_account_id:
        raise _refuse(
            _("The offset account can't be the loan account itself."),
            "finance.loan.offset_is_loan",
        )
    return offset_account


def _correct(
    session: Any, loan: Loan, balance: Decimal, offset_account: Any, reason: str, person: Any
) -> Any:
    from numo9.conversion.corrections import correct

    offset = _require_offset(loan, offset_account)
    contact = loan.contact if loan.contact_id is not None else None
    lines = [
        {
            "account": offset,
            "debit": balance if loan.is_borrowed else 0,
            "credit": 0 if loan.is_borrowed else balance,
        },
        {
            "account": loan.loan_account,
            "debit": 0 if loan.is_borrowed else balance,
            "credit": balance if loan.is_borrowed else 0,
            "contact": contact,
        },
    ]
    why = reason or _("Opening balance of %(loan)s") % {"loan": loan.label}
    return correct(session, lines, why, person).entry


def _post(
    loan: Loan,
    balance: Decimal,
    as_of: dt.date,
    offset_account: Any,
    description: str,
    person: Any,
) -> Any:
    from numo9.ledger.models import JournalCategory, JournalType
    from numo9.ledger.renumber import acting_as
    from numo9.ledger.services import post_journal
    from numo9.ledger.validation import JournalSpec
    from numo9.orgsettings.models import LockModule

    offset = _require_offset(loan, offset_account)
    with acting_as(person):
        return post_journal(
            JournalSpec(
                date=as_of,
                type=JournalType.ADJUSTMENT,
                journal_type=JournalCategory.ADJUSTING,
                narration=description,
                source_type=SOURCE_TYPE,
                source_id=str(loan.public_id),
                lines=_lines(loan, offset, balance, description),
            ),
            organisation=loan.organisation,
            user=person,
            module=LockModule.GL,
        )


def _check_link(loan: Loan, entry: Any, balance: Decimal) -> None:
    from numo9.ledger.models import JournalLine, JournalStatus

    if entry.organisation_id != loan.organisation_id or entry.status != JournalStatus.POSTED:
        raise _refuse(
            _("Link a posted journal of this organisation."), "finance.loan.entry_not_posted"
        )
    side = "credit" if loan.is_borrowed else "debit"
    if not JournalLine._base_manager.filter(
        organisation_id=loan.organisation_id,
        entry_id=entry.pk,
        account_id=int(loan.loan_account_id or 0),
        **{side: balance},
    ).exists():
        raise _refuse(
            _(
                "Journal %(journal)s has no %(amount)s on %(account)s, so it doesn't hold this "
                "loan's balance. Recode it to the loan account, or post the opening balance."
            ),
            "finance.loan.entry_mismatch",
            journal=_journal(entry),
            amount=_money(balance),
            account=str(loan.loan_account),
        )


__all__ = ["DisbursementRefused", "onboard_existing"]
