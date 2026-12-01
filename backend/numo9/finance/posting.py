"""Automatic loan posting (FN-03-T03, ADR-0010 §6): a schedule line becomes one journal entry.

``post_line(line, user=…, source=…)`` posts payment ``line.n`` of a loan through the posting
engine (C-02 ``post_journal()``: lock dates, closed periods, every journal rule), journal type
``loan_payment``, source ``finance.loan`` (the loan's public id), dated the line's payment date:

=========================================  ==========================================
borrowed                                    lent
=========================================  ==========================================
Dr loan account — principal (+ extra)       Dr bank — what reached the bank
Dr interest expense — interest              Cr loan receivable — principal (+ extra)
Dr interest expense — fee (when any)        Cr interest income — interest
Dr / Cr variance account (when any)         Cr interest income — fee; variance
Cr bank — what left the bank                (mirror)
=========================================  ==========================================

Lines of zero (interest on a 0 % loan, principal on an interest-only payment) are left out. The
entry is linked both ways: the schedule line becomes *posted* with ``posted_journal`` (the line is
then immutable, ADR-0010 §5) and a ``LoanPosting`` row keeps the amounts, who posted it (the
daily job, a person, a bank match) and the **idempotency key** ``loan:<loan>:v<version>:n<n>``.

**Once per line.** Everything runs in one transaction under a row lock on the loan, so two
workers (or the daily job and a bank match) posting the same loan wait for each other; the second
finds the line posted and returns the existing posting without posting anything
(``PostingResult.created`` False). A line of an older schedule version is resolved to the active
version's line with the same number (a posted line is copied into every later version unchanged,
so its posting is found whichever version is asked). The database backs this up: one payment
posting per loan and payment number (``finance_posting_one_per_payment``) and one row per
idempotency key.

**Locked periods hold, never move** (FN-03-T04). A payment dated on or before a lock date (the
Bank lock or the GL lock, A-05) or in a closed period (C-06) isn't refused and isn't moved: the
posting row becomes *held* with the lock's own message ("… is held: The General ledger lock date is
2027-12-31 (everyone) …"), ``PostingResult.held`` is True, nothing is posted, and the organisation's
accountants are notified once per reason (``finance.loan.payment_held``, A-07). The next attempt —
the daily job retries held payments — posts it once the date is open, on its own date.

**Overdue payments** (FN-03-T09) carry the loan's late fee: it is added as a fee line when they
post.

Refused (``PostingRefused``, codes ``finance.posting.*``): a loan that isn't active, a line that is
skipped (payment holiday), a loan without its loan, interest or bank account, a loan in another
currency than the organisation's (foreign-currency loans post with R-02's revaluation, not here).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import (
    Loan,
    LoanPosting,
    LoanScheduleLine,
    LoanScheduleVersion,
    LoanStatus,
    PostingKind,
    PostingSource,
    PostingStatus,
    ScheduleLineStatus,
    payment_key,
)

SOURCE_TYPE = "finance.loan"
ZERO = Decimal("0.00")
CENT = Decimal("0.01")


class PostingRefused(ValidationError):
    """The loan payment can't be posted (code ``finance.posting.…``)."""


def refuse(message: str, code: str, **params: Any) -> PostingRefused:
    return PostingRefused(message % params if params else message, code=code)


def money(value: Decimal) -> str:
    from numo9.ledger.validation import format_amount

    return format_amount(value)


def journal_label(entry: Any) -> str:
    from numo9.ledger.sequence import format_journal_number

    return format_journal_number(entry.organisation, entry.number) or str(entry.public_id)


def person_of(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


@dataclass(frozen=True)
class PostingResult:
    """What ``post_line`` did: the posting row and whether this call posted it."""

    posting: LoanPosting
    created: bool

    @property
    def entry(self) -> Any:
        return self.posting.entry

    @property
    def held(self) -> bool:
        """The payment couldn't post on its date (a lock date or a closed period)."""
        return self.posting.status == PostingStatus.HELD


@dataclass(frozen=True)
class Split:
    """How a payment is split between the accounts (all amounts ≥ 0, ``variance`` signed: + more
    left the bank than the schedule's payment, − less)."""

    principal: Decimal
    interest: Decimal
    extra: Decimal = ZERO
    fee: Decimal = ZERO
    variance: Decimal = ZERO

    @property
    def total(self) -> Decimal:
        """What left (borrowed) or reached (lent) the bank."""
        return self.principal + self.extra + self.interest + self.fee + self.variance


def active_line(loan: Loan, n: int) -> LoanScheduleLine | None:
    """Payment ``n`` of the loan's active schedule version (None when there is no such line)."""
    with org_context(loan.organisation):
        found: LoanScheduleLine | None = (
            LoanScheduleLine.objects.filter(
                organisation=loan.organisation, version__loan=loan, version__active=True, n=n
            )
            .select_related("version")
            .first()
        )
        return found


def existing_payment(loan: Loan, n: int) -> LoanPosting | None:
    """The payment posting row of ``n`` (posted, held or overdue), if any."""
    found: LoanPosting | None = LoanPosting.objects.filter(
        loan=loan, kind=PostingKind.PAYMENT, n=n, deleted_at__isnull=True
    ).first()
    return found


def check_postable(loan: Loan) -> None:
    """Refuse a loan whose payments can't post (module docstring)."""
    from .disbursement import _base_currency

    if loan.status != LoanStatus.ACTIVE:
        raise refuse(
            _("%(loan)s is %(status)s: only an active loan's payments are posted."),
            "finance.posting.not_active",
            loan=loan.label,
            status=str(loan.get_status_display()).lower(),
        )
    missing = [
        label
        for label, value in (
            (_("loan account"), loan.loan_account_id),
            (_("interest account"), loan.interest_account_id),
        )
        if value is None
    ]
    if missing:
        raise refuse(
            _("%(loan)s has no %(accounts)s. Confirm its accounts first, then post the payment."),
            "finance.posting.accounts_missing",
            loan=loan.label,
            accounts=_(" and ").join(str(m) for m in missing),
        )
    base = _base_currency(loan.organisation)
    if loan.currency != base:
        raise refuse(
            _(
                "%(loan)s is in %(currency)s: its payments are posted in %(currency)s with the "
                "foreign-currency revaluation (R-02), not automatically."
            ),
            "finance.posting.foreign_currency",
            loan=loan.label,
            currency=loan.currency,
        )


def journal_lines(
    loan: Loan,
    split: Split,
    bank_account: Any,
    description: str,
    *,
    fee_account: Any = None,
    variance_account: Any = None,
) -> list[Any]:
    """The payment's journal lines (module docstring table); zero amounts are left out."""
    from numo9.ledger.validation import LineSpec

    borrowed = loan.is_borrowed
    contact = loan.contact if loan.contact_id is not None else None

    def side(account: Any, amount: Decimal, *, owed_side: bool, with_contact: bool = False) -> Any:
        # owed_side: the debit of a borrowed loan (principal, interest, fee) — the credit of a lent
        # one; the bank is on the other side.
        debit = owed_side == borrowed
        return LineSpec(
            account=account,
            debit=amount if debit else ZERO,
            credit=ZERO if debit else amount,
            contact=contact if with_contact else None,
            description=description,
        )

    lines: list[Any] = []
    principal = split.principal + split.extra
    if principal > 0:
        lines.append(side(loan.loan_account, principal, owed_side=True, with_contact=True))
    if split.interest > 0:
        lines.append(side(loan.interest_account, split.interest, owed_side=True))
    if split.fee > 0:
        lines.append(side(fee_account or loan.interest_account, split.fee, owed_side=True))
    if split.variance != 0:
        if variance_account is None:
            raise refuse(
                _("Choose the account the difference of %(amount)s goes to."),
                "finance.posting.variance_account_required",
                amount=money(split.variance),
            )
        lines.append(side(variance_account, abs(split.variance), owed_side=split.variance > 0))
    if split.total <= 0:
        raise refuse(
            _("The payment is %(amount)s: there is nothing to post."),
            "finance.posting.nothing_to_post",
            amount=money(split.total),
        )
    lines.append(side(bank_account, split.total, owed_side=False))
    return lines


def _payments_count(version: LoanScheduleVersion) -> int:
    return int(
        LoanScheduleLine.objects.filter(organisation=version.organisation, version=version).count()
    )


def reason_of(error: Any) -> tuple[str, str]:
    """(code, message) of a lock or closed-period refusal (``LockedPeriod``, ``PeriodClosed``)."""
    detail = getattr(error, "detail", None)
    if isinstance(detail, dict):
        return str(detail.get("code", "")), str(detail.get("detail", ""))
    return str(getattr(error, "default_code", "")), str(error)


def hold(
    loan: Loan,
    found: LoanPosting | None,
    row: LoanScheduleLine,
    day: dt.date,
    split: Split,
    *,
    source: str,
    error: Any,
    person: Any,
) -> LoanPosting:
    """Keep payment ``row.n`` *held* with the lock's own message (FN-03-T04): never moved to
    another date; the daily job tries it again and it posts once the date is open. The
    organisation's accountants are told once per reason (``finance.loan.payment_held``)."""
    from numo9.audit import service as audit

    from .alerts import alert

    code, reason = reason_of(error)
    message = _(
        "Payment %(n)s of %(loan)s (%(date)s, %(amount)s) is held: %(reason)s It posts by itself "
        "once that date is open again; Numo9 never moves it to another date."
    ) % {
        "n": row.n,
        "loan": loan.label,
        "date": day.isoformat(),
        "amount": money(split.total),
        "reason": reason,
    }
    posting = found or LoanPosting(
        organisation=loan.organisation, loan=loan, kind=PostingKind.PAYMENT, n=row.n
    )
    told = posting.status == PostingStatus.HELD and posting.hold_code == code
    posting.status = PostingStatus.HELD
    posting.source = source
    posting.idempotency_key = payment_key(loan, row.version.version, row.n)
    posting.version = row.version
    posting.date = day
    posting.payment = split.total
    posting.principal = split.principal
    posting.interest = split.interest
    posting.extra = split.extra
    posting.fee = split.fee
    posting.variance = split.variance
    posting.hold_code = code[:60]
    posting.hold_message = message[:500]
    if posting.created_by_id is None:
        posting.created_by = person
    if not told:
        from django.utils import timezone

        posting.notified_at = timezone.now()
    posting.save()
    if not told:
        audit.record(
            "finance.loan.payment_held",
            obj=loan,
            meta={"n": row.n, "date": day.isoformat(), "code": code, "reason": reason[:500]},
            actor=person,
        )
        alert(
            "finance.loan.payment_held",
            loan,
            {
                "n": row.n,
                "amount": money(split.total),
                "date": day.isoformat(),
                "reason": reason,
            },
        )
    return posting


def post_payment(
    loan: Loan,
    n: int,
    *,
    user: Any = None,
    source: str = PostingSource.MANUAL,
    date: dt.date | None = None,
    bank_account: Any = None,
    extra: Decimal = ZERO,
    fee: Decimal = ZERO,
    variance: Decimal = ZERO,
    variance_account: Any = None,
    statement_line: Any = None,
    bank_transaction: Any = None,
) -> PostingResult:
    """Post payment ``n`` of ``loan`` once (module docstring); the building block of
    ``post_line``, the daily job and the bank-match confirmation (FN-03-T08: ``date``, the bank
    line's ``bank_account``, ``extra`` principal, ``fee`` and ``variance``)."""
    from numo9.audit import service as audit
    from numo9.ledger.models import JournalType
    from numo9.ledger.periods import PeriodClosed
    from numo9.ledger.renumber import acting_as
    from numo9.ledger.services import post_journal
    from numo9.ledger.validation import JournalSpec
    from numo9.orgsettings.locks import LockedPeriod
    from numo9.orgsettings.models import LockModule

    person = person_of(user)
    organisation = loan.organisation
    with org_context(organisation), transaction.atomic(), acting_as(person):
        locked = Loan._base_manager.select_for_update().get(pk=loan.pk)
        found = existing_payment(locked, n)
        if found is not None and found.status == PostingStatus.POSTED:
            return PostingResult(found, False)
        row = active_line(locked, n)
        if row is None:
            raise refuse(
                _("%(loan)s has no payment %(n)s in its schedule."),
                "finance.posting.no_such_payment",
                loan=locked.label,
                n=n,
            )
        if row.status == ScheduleLineStatus.POSTED:
            # Posted outside this service (or before FN-03): never posted again.
            raise refuse(
                _("Payment %(n)s of %(loan)s is already posted by journal %(journal)s."),
                "finance.posting.already_posted",
                n=n,
                loan=locked.label,
                journal=journal_label(row.posted_journal),
            )
        if row.status == ScheduleLineStatus.SKIPPED:
            raise refuse(
                _("Payment %(n)s of %(loan)s is skipped (a payment holiday): nothing to post."),
                "finance.posting.skipped",
                n=n,
                loan=locked.label,
            )
        check_postable(locked)
        bank = bank_account or locked.bank_account
        if bank is None:
            raise refuse(
                _("%(loan)s has no bank account. Choose the account its payments come from."),
                "finance.posting.bank_missing",
                loan=locked.label,
            )
        version = row.version
        day = date or row.date
        if found is not None and found.status == PostingStatus.OVERDUE:
            fee += found.fee  # the late fee of an overdue payment (FN-03-T09)
        split = Split(
            principal=row.principal - row.extra,
            interest=row.interest,
            extra=row.extra + extra,
            fee=fee,
            variance=variance,
        )
        count = _payments_count(version)
        description = _("Payment %(n)s of %(count)s — %(loan)s") % {
            "n": n,
            "count": count,
            "loan": locked.label,
        }
        try:
            entry = post_journal(
                JournalSpec(
                    date=day,
                    type=JournalType.LOAN_PAYMENT,
                    narration=description,
                    source_type=SOURCE_TYPE,
                    source_id=str(locked.public_id),
                    lines=journal_lines(
                        locked, split, bank, description, variance_account=variance_account
                    ),
                ),
                organisation=organisation,
                user=person,
                module=LockModule.BANK if getattr(bank, "is_bank", False) else LockModule.GL,
            )
        except (LockedPeriod, PeriodClosed) as error:
            held = hold(locked, found, row, day, split, source=source, error=error, person=person)
            return PostingResult(held, False)
        LoanScheduleLine._base_manager.filter(
            organisation_id=organisation.pk, id=row.id, status=ScheduleLineStatus.SCHEDULED
        ).update(status=ScheduleLineStatus.POSTED, posted_journal=entry)
        posting = found or LoanPosting(
            organisation=organisation, loan=locked, kind=PostingKind.PAYMENT, n=n
        )
        posting.status = PostingStatus.POSTED
        posting.source = source
        posting.idempotency_key = payment_key(locked, version.version, n)
        posting.version = version
        posting.date = day
        posting.payment = split.total
        posting.principal = split.principal
        posting.interest = split.interest
        posting.extra = split.extra
        posting.fee = split.fee
        posting.variance = split.variance
        posting.variance_account = variance_account
        posting.entry = entry
        posting.hold_code = posting.hold_message = ""
        posting.statement_line = statement_line
        posting.bank_transaction = bank_transaction
        if posting.created_by_id is None:
            posting.created_by = person
        posting.save()
        audit.record(
            "finance.loan.payment_posted",
            obj=locked,
            meta={
                "n": n,
                "version": version.version,
                "journal": entry.number,
                "date": day.isoformat(),
                "payment": f"{split.total:.2f}",
                "principal": f"{split.principal + split.extra:.2f}",
                "interest": f"{split.interest:.2f}",
                "source": source,
            },
            actor=person,
        )
        return PostingResult(posting, True)


def post_line(
    line: LoanScheduleLine, *, user: Any = None, source: str = PostingSource.MANUAL
) -> PostingResult:
    """Post schedule line ``line`` (module docstring): its loan's payment ``line.n``."""
    with org_context(line.organisation):
        loan = Loan._base_manager.get(pk=line.version.loan_id)
    return post_payment(loan, line.n, user=user, source=source)


__all__ = [
    "PostingRefused",
    "PostingResult",
    "SOURCE_TYPE",
    "Split",
    "active_line",
    "check_postable",
    "existing_payment",
    "hold",
    "journal_lines",
    "post_line",
    "post_payment",
]
