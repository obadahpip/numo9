"""The loan's status machine (FN-01-T10): draft → active → paid off / refinanced / written off.

Allowed moves are ``models.TRANSITIONS``; anything else is refused with
``finance.loan.illegal_transition`` naming both statuses (a paid-off loan never becomes active
again; a draft can't be paid off). Each move is one transaction under a row lock, sets
``status_changed_at`` and ``status_reason`` (the field diff is audited by the model) and records
``finance.loan.status_changed`` with from, to and reason (A-04).

Guards:

- **activate** (draft → active): the terms pass every FN-01-T05 rule; the loan account and the
  interest account are linked (provision them first, FN-01-T06); a fixed-term loan has its
  disbursement and first payment dates; the currency is the base currency until R-02;
- **pay off** (active → paid off): nothing is owed any more (``balances.outstanding`` = 0.00);
- **refinance** (active → refinanced) and **write off** (active → written off): a reason is
  required (the new lender or contract; why the balance won't be collected or paid).

**Terms are editable only in draft** (``check_terms_locked``, run on every save): once active the
contractual terms — amount, rate, compounding, frequency, term, payment, balloon, dates and the
other settings in ``TERM_FIELDS`` — change only through events (rate change, restructure: FN-02);
a date or amount that was still empty may be filled once (the disbursement date set by the
disbursement). **Archive** only when nothing is owed (draft or closed loans); restore brings it
back.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import CLOSED_STATUSES, TRANSITIONS, Loan, LoanStatus

#: The contractual terms: editable only while the loan is a draft.
TERM_FIELDS: tuple[str, ...] = (
    "type",
    "direction",
    "currency",
    "principal",
    "nominal_annual_rate",
    "rate_type",
    "compounding",
    "payment_frequency",
    "term_months",
    "amortisation_months",
    "payment_type",
    "payment_amount",
    "balloon_amount",
    "disbursement_date",
    "first_payment_date",
    "roll_to_business_day",
    "rate_change_basis",
    "is_revolving",
    "daily_balance_basis",
)


class StatusRefused(ValidationError):
    """A status change or an edit the loan's status doesn't allow (``finance.loan.…``)."""


def _refuse(message: str, code: str) -> StatusRefused:
    return StatusRefused(message, code=code)


def _label(status: str) -> str:
    return str(LoanStatus(status).label).lower()


def check_terms_locked(loan: Loan) -> None:
    """Refuse a change of the terms of a loan that is no longer a draft (module docstring)."""
    if loan.pk is None:
        return
    stored = Loan._base_manager.filter(pk=loan.pk).values("status", *TERM_FIELDS).first()
    if stored is None or stored["status"] == LoanStatus.DRAFT:
        return
    changed = [
        field
        for field in TERM_FIELDS
        if stored[field] is not None and _differs(stored[field], getattr(loan, field))
    ]
    if changed:
        names = ", ".join(str(getattr(Loan._meta.get_field(f), "verbose_name", f)) for f in changed)
        raise _refuse(
            _(
                "%(loan)s is %(status)s, so its terms are fixed (%(fields)s). Record a rate "
                "change or a restructure instead."
            )
            % {"loan": loan.label, "status": _label(stored["status"]), "fields": names},
            "finance.loan.terms_locked",
        )


def _differs(old: Any, new: Any) -> bool:
    if isinstance(old, Decimal) and new is not None:
        try:
            return old != Decimal(str(new))
        except ArithmeticError:
            return True
    return bool(old != new)


def _move(loan: Loan, to: str, *, reason: str = "", user: Any = None) -> Loan:
    from numo9.audit import service as audit

    person = user if getattr(user, "is_authenticated", False) else None
    with org_context(loan.organisation), transaction.atomic():
        locked = Loan._base_manager.select_for_update().get(pk=loan.pk)
        if to not in TRANSITIONS[locked.status]:
            raise _refuse(
                _("A %(from)s loan can't become %(to)s. %(hint)s")
                % {
                    "from": _label(locked.status),
                    "to": _label(to),
                    "hint": _hint(locked.status),
                },
                "finance.loan.illegal_transition",
            )
        _guard(locked, to, reason)
        before = locked.status
        locked.status = to
        locked.status_changed_at = timezone.now()
        locked.status_reason = reason.strip()
        locked.save(update_fields=["status", "status_changed_at", "status_reason", "updated_at"])
        audit.record(
            "finance.loan.status_changed",
            obj=locked,
            meta={"from": before, "to": to, "reason": locked.status_reason},
            actor=person,
        )
        return locked


def _hint(status: str) -> str:
    if status == LoanStatus.DRAFT:
        return str(_("Activate it first."))
    if status in CLOSED_STATUSES:
        return str(_("It is closed: record a new loan instead."))
    return ""


def _guard(loan: Loan, to: str, reason: str) -> None:
    from .balances import outstanding

    if to == LoanStatus.ACTIVE:
        _guard_activation(loan)
    elif to == LoanStatus.PAID_OFF:
        owed = outstanding(loan)
        if owed != 0:
            from numo9.ledger.validation import format_amount

            raise _refuse(
                _(
                    "%(loan)s still has %(owed)s outstanding. Record the final payment first, "
                    "or write the rest off with a reason."
                )
                % {"loan": loan.label, "owed": format_amount(owed)},
                "finance.loan.balance_outstanding",
            )
    elif to in (LoanStatus.REFINANCED, LoanStatus.WRITTEN_OFF) and not reason.strip():
        raise _refuse(
            _("Say why (the new lender or contract, or why the balance won't be settled)."),
            "finance.loan.reason_required",
        )


def _guard_activation(loan: Loan) -> None:
    from .disbursement import _base_currency
    from .validation import validate_loan

    validate_loan(loan)
    if loan.loan_account_id is None or loan.interest_account_id is None:
        raise _refuse(
            _(
                "%(loan)s needs its loan and interest accounts before it is activated. Confirm "
                "the accounts Numo9 proposes, or choose existing ones."
            )
            % {"loan": loan.label},
            "finance.loan.accounts_missing",
        )
    if not loan.is_revolving and (
        loan.first_payment_date is None or (loan.disbursement_date is None and not loan.is_existing)
    ):
        raise _refuse(
            _(
                "Enter the disbursement date and the first payment date before activating "
                "%(loan)s: the schedule starts from them."
            )
            % {"loan": loan.label},
            "finance.loan.dates_required",
        )
    base = _base_currency(loan.organisation)
    if loan.currency != base:
        raise _refuse(
            _(
                "%(loan)s is in %(currency)s. Loans in another currency than %(base)s can be "
                "activated once foreign-currency posting (R-02) is available."
            )
            % {"loan": loan.label, "currency": loan.currency, "base": base},
            "finance.loan.foreign_currency",
        )


def activate(loan: Loan, *, user: Any = None) -> Loan:
    return _move(loan, LoanStatus.ACTIVE, user=user)


def mark_paid_off(loan: Loan, *, reason: str = "", user: Any = None) -> Loan:
    return _move(loan, LoanStatus.PAID_OFF, reason=reason, user=user)


def mark_refinanced(loan: Loan, *, reason: str, user: Any = None) -> Loan:
    return _move(loan, LoanStatus.REFINANCED, reason=reason, user=user)


def write_off(loan: Loan, *, reason: str, user: Any = None) -> Loan:
    return _move(loan, LoanStatus.WRITTEN_OFF, reason=reason, user=user)


#: The API's ``POST …/status`` targets.
CHANGES: dict[str, Callable[..., Loan]] = {
    LoanStatus.ACTIVE: activate,
    LoanStatus.PAID_OFF: mark_paid_off,
    LoanStatus.REFINANCED: mark_refinanced,
    LoanStatus.WRITTEN_OFF: write_off,
}


def archive(loan: Loan, *, user: Any = None) -> Loan:
    from numo9.audit import service as audit

    from .balances import outstanding

    person = user if getattr(user, "is_authenticated", False) else None
    with org_context(loan.organisation), transaction.atomic():
        locked = Loan._base_manager.select_for_update().get(pk=loan.pk)
        if locked.status == LoanStatus.ACTIVE:
            raise _refuse(
                _("%(loan)s is active. Pay it off, refinance or write it off before archiving.")
                % {"loan": locked.label},
                "finance.loan.archive_active",
            )
        if outstanding(locked) != 0:
            raise _refuse(
                _("%(loan)s still has a balance: a loan is archived only when nothing is owed.")
                % {"loan": locked.label},
                "finance.loan.archive_balance",
            )
        if locked.archived_at is None:
            locked.archived_at = timezone.now()
            locked.save(update_fields=["archived_at", "updated_at"])
            audit.record("finance.loan.archived", obj=locked, actor=person)
        return locked


def restore(loan: Loan, *, user: Any = None) -> Loan:
    from numo9.audit import service as audit

    person = user if getattr(user, "is_authenticated", False) else None
    with org_context(loan.organisation), transaction.atomic():
        locked = Loan._base_manager.select_for_update().get(pk=loan.pk)
        if locked.archived_at is not None:
            locked.archived_at = None
            locked.save(update_fields=["archived_at", "updated_at"])
            audit.record("finance.loan.restored", obj=locked, actor=person)
        return locked
