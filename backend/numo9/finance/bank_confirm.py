"""Confirm a bank line as a loan payment (FN-03-T08): the split posts instead of a single expense.

``confirm_bank_match(loan, n, bank_line, difference=…, variance_account=…, user=…)`` — in **one
transaction**:

1. the bank line must still be open (``bank_match.open_line``: not reconciled, not used by another
   loan posting, not voided) and payment ``n`` of the loan unposted;
2. **the difference** — bank amount − scheduled payment — is never silent: when it isn't 0.00 the
   person chooses (``Difference``) or the confirmation is refused
   (``finance.posting.difference_choice_required``, naming both amounts):

   - ``extra`` (more paid only) — **extra principal**: an FN-02 extra-payment event for payment
     ``n`` (``schedules.commit``: a new schedule version, "Extra payment of 50.00 with payment
     15 (bank line of 2028-02-01)"); payment ``n`` of the new version is the bank amount and posts
     with its extra on the loan account;
   - ``fee`` (more paid only) — a **loan fee**: Dr interest expense (borrowed) for the difference;
   - ``variance`` — Dr (more paid) or Cr (less paid) the **account the person chooses**;

3. what the bank line was is undone first: a spend / receive money transaction is **voided** (its
   journal reversed, F-01 ``void_bank_transaction``) — a draft coding a bank rule left on a
   statement line is voided and unlinked from it; a posted transaction whose bank line is already
   reconciled is refused (unreconcile it first);
4. the payment posts through ``posting.post_payment`` (source *bank match*) dated the **bank
   line's date** on the bank line's own ledger account; the posting row keeps the statement line
   or the transaction (never suggested again);
5. a statement line is **matched** to the new journal's bank line (F-05 ``record_match``, source
   *created from the line*) when its account reconciles.

Audited ``finance.loan.bank_match_confirmed`` (loan, payment, bank line, difference and choice).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .bank_match import BANK_TRANSACTION, STATEMENT_LINE, BankLine, open_line
from .models import Loan, PostingSource, ScheduleLineStatus
from .overdue import late_fee_of
from .posting import (
    PostingResult,
    active_line,
    journal_label,
    money,
    person_of,
    post_payment,
    refuse,
)

ZERO = Decimal("0.00")


class Difference(StrEnum):
    EXTRA = "extra"
    FEE = "fee"
    VARIANCE = "variance"


@dataclass(frozen=True)
class Confirmation:
    result: PostingResult
    difference: Decimal
    choice: str
    version: int | None = None  # the schedule version an extra payment created


def _undo_transaction(txn: Any, person: Any) -> None:
    from numo9.banking.models import BankTransactionStatus, ReconciliationLedgerItem
    from numo9.banking.transactions import void_bank_transaction

    if txn.status == BankTransactionStatus.VOIDED:
        return
    if (
        txn.journal_entry_id is not None
        and ReconciliationLedgerItem.objects.filter(
            entry_id=txn.journal_entry_id, active=True
        ).exists()
    ):
        raise refuse(
            _(
                "The spend of %(amount)s on %(date)s is already reconciled. Unreconcile it first, "
                "then confirm it as the loan payment."
            ),
            "finance.posting.bank_line_reconciled",
            amount=money(txn.total),
            date=txn.date.isoformat(),
        )
    void_bank_transaction(txn, user=person)


def _extra(loan: Loan, n: int, amount: Decimal, bank_line: BankLine, person: Any) -> int:
    from .schedule import ExtraPayment
    from .schedules import commit

    row = active_line(loan, n)
    if row is None:  # pragma: no cover - checked by the caller under the same lock
        raise refuse(
            _("Payment %(n)s isn't in the schedule."), "finance.posting.no_such_payment", n=n
        )
    reason = _("Extra payment of %(amount)s with payment %(n)s (bank line of %(date)s)") % {
        "amount": money(amount),
        "n": n,
        "date": bank_line.date.isoformat(),
    }
    made = commit(loan, ExtraPayment(row.due, amount, from_n=n), reason, person)
    after = active_line(loan, n)
    if after is None or after.payment != bank_line.amount:
        raise refuse(
            _(
                "With the extra payment, payment %(n)s would be %(payment)s, not the bank's "
                "%(amount)s. Choose a fee or a variance account for the difference instead."
            ),
            "finance.posting.extra_mismatch",
            n=n,
            payment=money(after.payment if after is not None else ZERO),
            amount=money(bank_line.amount),
        )
    return made.version.version if made.version is not None else 0


def confirm_bank_match(
    loan: Loan,
    n: int,
    bank_line: BankLine,
    *,
    difference: str | None = None,
    variance_account: Any = None,
    user: Any = None,
) -> Confirmation:
    """Post payment ``n`` from ``bank_line`` (module docstring)."""
    from numo9.audit import service as audit

    person = person_of(user)
    organisation = loan.organisation
    with org_context(organisation), transaction.atomic():
        locked = Loan._base_manager.select_for_update().get(pk=loan.pk)
        if bank_line.obj.organisation_id != organisation.pk:
            raise refuse(_("Choose a bank line of this organisation."), "finance.posting.bank_line")
        if not open_line(bank_line):
            raise refuse(
                _(
                    "The bank line of %(date)s (%(amount)s) is already matched, coded or used by "
                    "a loan payment."
                ),
                "finance.posting.bank_line_used",
                date=bank_line.date.isoformat(),
                amount=money(bank_line.amount),
            )
        if locked.is_borrowed == bank_line.money_in:
            raise refuse(
                _(
                    "Money %(direction)s can't be a payment of %(loan)s: a borrowed loan is paid "
                    "out of the bank, a lent loan is paid into it."
                ),
                "finance.posting.bank_line_direction",
                direction=_("in") if bank_line.money_in else _("out"),
                loan=locked.label,
            )
        row = active_line(locked, n)
        if row is None or row.status != ScheduleLineStatus.SCHEDULED:
            journal = row.posted_journal if row is not None else None
            raise refuse(
                _("Payment %(n)s of %(loan)s isn't waiting to be posted%(posted)s."),
                "finance.posting.not_open",
                n=n,
                loan=locked.label,
                posted=(
                    _(" (it is posted by journal %(journal)s)")
                    % {"journal": journal_label(journal) if journal is not None else "—"}
                    if row is not None and row.status == ScheduleLineStatus.POSTED
                    else ""
                ),
            )
        late = late_fee_of(locked, n)  # an overdue payment's late fee (FN-03-T09)
        gap = bank_line.amount - row.payment - late
        choice = Difference(difference) if difference else None
        if gap != 0 and choice is None:
            raise refuse(
                _(
                    "The bank line is %(amount)s, %(gap)s %(more)s than payment %(n)s "
                    "(%(payment)s). Choose where the difference goes: extra principal, a loan "
                    "fee or a variance account."
                ),
                "finance.posting.difference_choice_required",
                amount=money(bank_line.amount),
                gap=money(abs(gap)),
                more=_("more") if gap > 0 else _("less"),
                n=n,
                payment=money(row.payment + late),
            )
        if gap < 0 and choice in (Difference.EXTRA, Difference.FEE):
            raise refuse(
                _(
                    "The bank line is %(gap)s less than payment %(n)s: only a variance account "
                    "can take a shortfall."
                ),
                "finance.posting.shortfall_needs_variance",
                gap=money(-gap),
                n=n,
            )
        if gap != 0 and choice == Difference.VARIANCE and variance_account is None:
            raise refuse(
                _("Choose the account the difference of %(gap)s goes to."),
                "finance.posting.variance_account_required",
                gap=money(gap),
            )
        if variance_account is not None and variance_account.organisation_id != organisation.pk:
            raise refuse(_("Choose an account of this organisation."), "finance.posting.account")

        statement_line = txn = None
        if bank_line.kind == STATEMENT_LINE:
            statement_line = bank_line.obj
            coded = statement_line.bank_transaction
            if coded is not None:
                _undo_transaction(coded, person)
                from numo9.banking.models import StatementLine, StatementLineStatus

                StatementLine._base_manager.filter(pk=statement_line.pk).update(
                    bank_transaction=None, applied_rule=None, status=StatementLineStatus.UNCODED
                )
                statement_line.refresh_from_db()
        elif bank_line.kind == BANK_TRANSACTION:
            txn = bank_line.obj
            _undo_transaction(txn, person)

        version = None
        extra = fee = variance = ZERO
        if gap != 0 and choice == Difference.EXTRA:
            version = _extra(locked, n, gap, bank_line, person)
        elif gap != 0 and choice == Difference.FEE:
            fee = gap
        elif gap != 0:
            variance = gap
        result = post_payment(
            locked,
            n,
            user=person,
            source=PostingSource.BANK_MATCH,
            date=bank_line.date,
            bank_account=bank_line.bank_account.gl_account,
            extra=extra,
            fee=fee,
            variance=variance,
            variance_account=variance_account if variance else None,
            statement_line=statement_line,
            bank_transaction=txn,
        )
        if result.held:
            return Confirmation(result, gap, str(choice or ""), version)
        if statement_line is not None and bank_line.bank_account.is_reconciled_tracking:
            _match(statement_line, result, person)
        audit.record(
            "finance.loan.bank_match_confirmed",
            obj=locked,
            meta={
                "n": n,
                "bank_line": {"kind": bank_line.kind, "id": bank_line.id},
                "amount": f"{bank_line.amount:.2f}",
                "difference": f"{gap:.2f}",
                "choice": str(choice or ""),
                "journal": result.entry.number if result.entry is not None else None,
                "version": version,
            },
            actor=person,
        )
        return Confirmation(result, gap, str(choice or ""), version)


def _match(statement_line: Any, result: PostingResult, person: Any) -> None:
    from numo9.banking.models import ReconciliationSource
    from numo9.banking.reconciliation.ledger import candidates_of_entry
    from numo9.banking.reconciliation.matching import lock_lines, record_match

    (locked,) = lock_lines([statement_line])
    record_match(
        [locked],
        candidates_of_entry(locked.bank_account, result.entry),
        user=person,
        source=ReconciliationSource.CREATE,
        meta={"loan_posting": str(result.posting.public_id)},
    )


__all__ = ["Confirmation", "Difference", "confirm_bank_match"]
