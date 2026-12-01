"""Loan disbursement (FN-01-T07): the principal reaches the loan account **once**.

A loan's disbursement is recorded in one of two ways (ADR-0010 §6):

- ``disburse(loan, account=…, date=…, user=…)`` **posts** it through the posting engine (C-02
  ``post_journal()``: locks, closed periods, every journal rule) — borrowed: Dr the bank (or the
  dealer / clearing account the lender paid) / Cr the loan's liability account; lent: Dr the
  loan's receivable account / Cr the bank — for the principal, dated the disbursement date,
  journal type ``loan_disbursement`` (FN-03-T02), source ``finance.loan``;
- ``link_disbursement(loan, entry, user=…)`` **links** a posted entry that already holds it (the
  bank transaction recorded when the money arrived, recoded to the loan account) and posts
  nothing.

Either way the loan keeps that one entry (``Loan.disbursement_entry``; a database constraint
lets an entry be the disbursement of one loan only). A second disburse or link is refused
(``finance.loan.already_disbursed``, naming the journal). Both run under a row lock on the loan.

Before posting, ``possible_duplicates`` looks for posted entries with a line of the same amount
on the same account within 7 days of the date — the money may already be in the books (the
plan's "duplicate detector on amount/date"). ``disburse`` refuses while there is one
(``finance.loan.possible_duplicate``, naming them) unless the caller confirms it is not the
same money (``not_duplicate=True``) — or links it instead.

Refused too: a loan without its loan account (provision accounts first), a closed loan, a loan in
another currency than the organisation's (foreign-currency posting is R-02), no account or date.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import CLOSED_STATUSES, Loan

SOURCE_TYPE = "finance.loan"
DUPLICATE_WINDOW = dt.timedelta(days=7)


class DisbursementRefused(ValidationError):
    """The disbursement can't be posted or linked (code ``finance.loan.…``)."""


def _refuse(message: str, code: str, **params: Any) -> DisbursementRefused:
    return DisbursementRefused(message % params if params else message, code=code)


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def _journal(entry: Any) -> str:
    return f"JE-{entry.number:06d}" if entry.number else str(entry.public_id)


def _base_currency(organisation: Any) -> str:
    from numo9.currencies.rates import base_currency

    return base_currency(organisation)


def _check(loan: Loan) -> None:
    if loan.disbursement_entry_id is not None:
        raise _refuse(
            _(
                "%(loan)s is already disbursed by journal %(journal)s. A loan is disbursed once: "
                "reverse that journal first if it was wrong."
            ),
            "finance.loan.already_disbursed",
            loan=loan.label,
            journal=_journal(loan.disbursement_entry),
        )
    if loan.opening_source:
        raise _refuse(
            _(
                "%(loan)s is an existing loan: its balance entered the books as an opening "
                "balance, so it isn't disbursed again."
            ),
            "finance.loan.already_opened",
            loan=loan.label,
        )
    if loan.is_revolving:
        raise _refuse(
            _(
                "%(loan)s is a revolving line of credit: record each draw instead of a "
                "disbursement of the whole limit."
            ),
            "finance.loan.revolving",
            loan=loan.label,
        )
    if loan.status in CLOSED_STATUSES:
        raise _refuse(
            _("%(loan)s is %(status)s: it can't be disbursed."),
            "finance.loan.closed",
            loan=loan.label,
            status=str(loan.get_status_display()).lower(),
        )
    if loan.loan_account_id is None:
        raise _refuse(
            _(
                "%(loan)s has no loan account yet. Confirm its accounts first (Numo9 proposes "
                "them), then record the disbursement."
            ),
            "finance.loan.accounts_missing",
            loan=loan.label,
        )


def _lines(loan: Loan, account: Any, amount: Decimal) -> list[Any]:
    from numo9.ledger.validation import LineSpec

    contact = loan.contact if loan.contact_id is not None else None
    description = _("Disbursement — %(loan)s") % {"loan": loan.label}
    loan_line = LineSpec(
        account=loan.loan_account,
        debit=Decimal(0) if loan.is_borrowed else amount,
        credit=amount if loan.is_borrowed else Decimal(0),
        contact=contact,
        description=description,
    )
    money_line = LineSpec(
        account=account,
        debit=amount if loan.is_borrowed else Decimal(0),
        credit=Decimal(0) if loan.is_borrowed else amount,
        description=description,
    )
    return [money_line, loan_line] if loan.is_borrowed else [loan_line, money_line]


def possible_duplicates(loan: Loan, account: Any, date: dt.date) -> list[Any]:
    """Posted entries with a line of the principal on ``account`` (the side the disbursement
    would post) within ``DUPLICATE_WINDOW`` of ``date`` — the money may already be recorded."""
    from numo9.ledger.models import LOCKED_STATUSES, JournalEntry, JournalLine

    side = "debit" if loan.is_borrowed else "credit"
    with org_context(loan.organisation):
        entry_ids = (
            JournalLine._base_manager.filter(
                organisation_id=loan.organisation_id,
                account_id=account.pk,
                entry__status__in=LOCKED_STATUSES,
                entry__date__gte=date - DUPLICATE_WINDOW,
                entry__date__lte=date + DUPLICATE_WINDOW,
                entry__reversal_of__isnull=True,
                **{side: loan.principal},
            )
            .values_list("entry_id", flat=True)
            .distinct()
        )
        return list(
            JournalEntry._base_manager.filter(pk__in=list(entry_ids), reversed_by__isnull=True)
            .exclude(pk=loan.disbursement_entry_id or 0)
            .order_by("date", "number")
        )


def disburse(
    loan: Loan,
    *,
    account: Any = None,
    date: dt.date | None = None,
    user: Any = None,
    not_duplicate: bool = False,
) -> Loan:
    """Post the disbursement once (module docstring); returns the updated loan."""
    from numo9.audit import service as audit
    from numo9.ledger.models import JournalType
    from numo9.ledger.renumber import acting_as
    from numo9.ledger.services import post_journal
    from numo9.ledger.validation import JournalSpec
    from numo9.orgsettings.models import LockModule

    person = _person(user)
    organisation = loan.organisation
    with org_context(organisation), transaction.atomic(), acting_as(person):
        locked = Loan._base_manager.select_for_update().get(pk=loan.pk)
        _check(locked)
        account = account or locked.bank_account
        if account is None:
            raise _refuse(
                _(
                    "Choose the account the money went to (the bank, or the dealer's clearing "
                    "account)."
                ),
                "finance.loan.disbursement_account_required",
            )
        if account.organisation_id != organisation.pk:
            raise _refuse(_("Choose an account of this organisation."), "finance.loan.account")
        if account.pk == locked.loan_account_id:
            raise _refuse(
                _("The money goes to a bank or clearing account, not to the loan account itself."),
                "finance.loan.disbursement_account_is_loan",
            )
        date = date or locked.disbursement_date
        if date is None:
            raise _refuse(
                _("Enter the disbursement date — the day the money was paid out."),
                "finance.loan.disbursement_date_required",
            )
        base = _base_currency(organisation)
        if locked.currency != base:
            raise _refuse(
                _(
                    "%(loan)s is in %(currency)s. Posting in another currency than %(base)s comes "
                    "with foreign-currency posting (R-02); record it in %(base)s for now."
                ),
                "finance.loan.foreign_currency",
                loan=locked.label,
                currency=locked.currency,
                base=base,
            )
        if not not_duplicate:
            found = possible_duplicates(locked, account, date)
            if found:
                raise _refuse(
                    _(
                        "%(account)s already has %(amount)s on %(journals)s, close to %(date)s. If "
                        "that is this loan's money, link that entry instead; if not, confirm to "
                        "post the disbursement."
                    ),
                    "finance.loan.possible_duplicate",
                    account=str(account),
                    amount=f"{locked.principal:,.2f}",
                    journals=", ".join(_journal(e) for e in found),
                    date=date.isoformat(),
                )
        entry = post_journal(
            JournalSpec(
                date=date,
                type=JournalType.LOAN_DISBURSEMENT,
                narration=_("Disbursement — %(loan)s") % {"loan": locked.label},
                source_type=SOURCE_TYPE,
                source_id=str(locked.public_id),
                lines=_lines(locked, account, locked.principal),
            ),
            organisation=organisation,
            user=person,
            module=LockModule.BANK if account.is_bank else LockModule.GL,
        )
        locked.disbursement_entry = entry
        locked.disbursement_linked = False
        locked.disbursement_account = account
        if locked.disbursement_date is None:
            locked.disbursement_date = date
        locked.save(
            update_fields=[
                "disbursement_entry",
                "disbursement_linked",
                "disbursement_account",
                "disbursement_date",
                "updated_at",
            ]
        )
        audit.record(
            "finance.loan.disbursed",
            obj=locked,
            meta={"journal": entry.number, "amount": f"{locked.principal:.2f}", "linked": False},
            actor=person,
        )
        return locked


def link_disbursement(loan: Loan, entry: Any, *, user: Any = None) -> Loan:
    """Link a posted entry that already holds the disbursement; posts nothing."""
    from numo9.audit import service as audit
    from numo9.ledger.models import JournalLine, JournalStatus

    person = _person(user)
    organisation = loan.organisation
    with org_context(organisation), transaction.atomic():
        locked = Loan._base_manager.select_for_update().get(pk=loan.pk)
        _check(locked)
        if entry.organisation_id != organisation.pk:
            raise _refuse(_("Choose a journal of this organisation."), "finance.loan.entry")
        if entry.status != JournalStatus.POSTED:
            raise _refuse(
                _("Journal %(journal)s isn't posted (it is %(status)s). Link a posted journal."),
                "finance.loan.entry_not_posted",
                journal=_journal(entry),
                status=str(entry.get_status_display()).lower(),
            )
        side = "credit" if locked.is_borrowed else "debit"
        loan_account_id = int(locked.loan_account_id or 0)
        lines = JournalLine._base_manager.filter(
            organisation_id=organisation.pk, entry_id=entry.pk, account_id=loan_account_id
        )
        if not lines.filter(**{side: locked.principal}).exists():
            raise _refuse(
                _(
                    "Journal %(journal)s has no %(side)s of %(amount)s on %(account)s, so it "
                    "isn't this loan's disbursement. Recode the entry to the loan account, or "
                    "post the disbursement instead."
                ),
                "finance.loan.entry_mismatch",
                journal=_journal(entry),
                side=_("credit") if locked.is_borrowed else _("debit"),
                amount=f"{locked.principal:,.2f}",
                account=str(locked.loan_account),
            )
        if (
            Loan._base_manager.filter(disbursement_entry=entry, deleted_at__isnull=True)
            .exclude(pk=locked.pk)
            .exists()
        ):
            raise _refuse(
                _("Journal %(journal)s is already the disbursement of another loan."),
                "finance.loan.entry_taken",
                journal=_journal(entry),
            )
        money_side = "debit" if locked.is_borrowed else "credit"
        other = (
            JournalLine._base_manager.filter(
                organisation_id=organisation.pk, entry_id=entry.pk, **{f"{money_side}__gt": 0}
            )
            .exclude(account_id=loan_account_id)
            .select_related("account")
            .first()
        )
        locked.disbursement_entry = entry
        locked.disbursement_linked = True
        locked.disbursement_account = other.account if other is not None else None
        if locked.disbursement_date is None:
            locked.disbursement_date = entry.date
        locked.save(
            update_fields=[
                "disbursement_entry",
                "disbursement_linked",
                "disbursement_account",
                "disbursement_date",
                "updated_at",
            ]
        )
        audit.record(
            "finance.loan.disbursed",
            obj=locked,
            meta={"journal": entry.number, "amount": f"{locked.principal:.2f}", "linked": True},
            actor=person,
        )
        return locked
