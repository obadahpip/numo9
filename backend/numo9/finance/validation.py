"""Loan validation (FN-01-T05): every rule a loan's terms must meet, in plain language.

``validate_loan(loan)`` checks the whole record and raises ``LoanInvalid`` — a Django
``ValidationError`` with ``{field: [error, …]}`` — listing **every** problem at once (the editor
shows each on its field), each with a stable code (``finance.loan.…``) and a message that says
what is wrong, names the values and says how to fix it (phase plan §3.5; never "invalid" alone).
``Loan.clean`` runs it, so ``full_clean()`` and the API apply the same rules.

Rules:

- **ranges** — the amount is above zero; the annual rate is from 0 % to 100 %; the term is 1 to
  600 months and the amortization period, when given, is at least the term; a balloon is not
  negative and **less than the amount**; a custom payment has its amount, above zero;
- **date order** — the money is paid out (disbursement) **on or before the first payment**;
- **frequency / term** — the term (amortization) makes a whole number of payments at the payment
  frequency (weekly payments need a multiple of 3 months, every two weeks a multiple of 6,
  quarterly a multiple of 3, yearly a multiple of 12; monthly and twice a month always fit);
- **frequency / compounding / payment type combinations** — an interest-only loan repays the whole
  amount at the end, so it has no separate balloon; a loan charged on the daily balance
  (``daily_balance_basis``, FN-01-T09) compounds daily or not at all; a revolving line of credit
  (``is_revolving``, FN-01-T09) has interest-only or custom payments — it is never amortised;
- **what a loan needs** — a term unless it is revolving or has a custom payment (a shareholder
  loan on demand); a currency code of three letters;
- **links** — the contact and accounts are the organisation's; the loan account is a liability
  (borrowed) or an asset (lent), the interest account an expense (borrowed) or revenue (lent),
  the bank account a bank account.

``validate_rate_change`` and ``validate_fee`` check the FN-01-T04 rows the same way.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from decimal import Decimal
from math import gcd
from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.utils import translation
from django.utils.translation import gettext as _

if TYPE_CHECKING:
    from .models import Loan, LoanFee, LoanRateChange

MAX_RATE = Decimal("100")
MAX_TERM_MONTHS = 600  # 50 years


class LoanInvalid(ValidationError):
    """The loan breaks one or more rules: ``{field: [ValidationError(message, code)]}``."""


def _date(value: dt.date) -> str:
    from numo9.documents.formatting import format_date

    return format_date(value, translation.get_language())


def _amount(value: Decimal) -> str:
    from numo9.ledger.validation import format_amount

    return format_amount(value)


def _rate(value: Decimal) -> str:
    return f"{value.normalize():f}"


class _Errors:
    def __init__(self) -> None:
        self.found: dict[str, list[ValidationError]] = defaultdict(list)

    def add(self, field: str, message: str, code: str) -> None:
        self.found[field].append(ValidationError(message, code=code))

    def raise_if_any(self) -> None:
        if self.found:
            raise LoanInvalid(dict(self.found))


def term_multiple(payments_per_year: int) -> int:
    """The smallest number of months that holds a whole number of payments (weekly: 3)."""
    return 12 // gcd(12, payments_per_year)


def validate_loan(loan: Loan) -> None:
    """Raise ``LoanInvalid`` listing every rule the loan breaks (module docstring)."""
    errors = _Errors()
    _ranges(loan, errors)
    _dates(loan, errors)
    _frequency(loan, errors)
    _combinations(loan, errors)
    _links(loan, errors)
    errors.raise_if_any()


def _ranges(loan: Loan, errors: _Errors) -> None:
    from .models import PaymentType

    principal = loan.principal
    if principal is None or principal <= 0:
        errors.add(
            "principal",
            _("Enter the amount of the loan, above zero (for example 35,000.00)."),
            "finance.loan.principal_required",
        )
    rate = loan.nominal_annual_rate
    if rate is None or rate < 0:
        errors.add(
            "nominal_annual_rate",
            _("Enter the yearly interest rate from the contract, 0 or more (for example 6.99)."),
            "finance.loan.rate_negative",
        )
    elif rate > MAX_RATE:
        errors.add(
            "nominal_annual_rate",
            _(
                "An annual rate of %(rate)s %% is above 100 %%. Enter the yearly rate as a "
                "percentage, for example 6.99 for 6.99 %%."
            )
            % {"rate": _rate(rate)},
            "finance.loan.rate_too_high",
        )
    term = loan.term_months
    if term is not None and not 1 <= term <= MAX_TERM_MONTHS:
        errors.add(
            "term_months",
            _("A term is from 1 to %(max)d months (50 years). You entered %(term)d.")
            % {"max": MAX_TERM_MONTHS, "term": term},
            "finance.loan.term_range",
        )
    amortisation = loan.amortisation_months
    if amortisation is not None:
        if not 1 <= amortisation <= MAX_TERM_MONTHS:
            errors.add(
                "amortisation_months",
                _("An amortization period is from 1 to %(max)d months. You entered %(months)d.")
                % {"max": MAX_TERM_MONTHS, "months": amortisation},
                "finance.loan.amortisation_range",
            )
        elif term is not None and amortisation < term:
            errors.add(
                "amortisation_months",
                _(
                    "The amortization period (%(amortisation)d months) is shorter than the term "
                    "(%(term)d months). Make it at least %(term)d months, or leave it empty to "
                    "use the term."
                )
                % {"amortisation": amortisation, "term": term},
                "finance.loan.amortisation_short",
            )
    balloon = loan.balloon_amount
    if balloon is not None:
        if balloon < 0:
            errors.add(
                "balloon_amount",
                _("A balloon payment can't be negative. Enter 0 or leave it empty for none."),
                "finance.loan.balloon_negative",
            )
        elif principal is not None and principal > 0 and balloon >= principal:
            errors.add(
                "balloon_amount",
                _(
                    "The balloon (%(balloon)s) must be less than the amount (%(principal)s). "
                    "Lower the balloon or verify the amount."
                )
                % {"balloon": _amount(balloon), "principal": _amount(principal)},
                "finance.loan.balloon_too_high",
            )
    if loan.payment_type == PaymentType.CUSTOM and (
        loan.payment_amount is None or loan.payment_amount <= 0
    ):
        errors.add(
            "payment_amount",
            _("Enter the payment from the contract, above zero, or choose another payment type."),
            "finance.loan.payment_required",
        )
    currency = (loan.currency or "").strip()
    if len(currency) != 3 or not currency.isalpha():
        errors.add(
            "currency",
            _("Use a three-letter currency code, for example CAD or USD."),
            "finance.loan.currency_invalid",
        )
    else:
        loan.currency = currency.upper()


def _dates(loan: Loan, errors: _Errors) -> None:
    paid_out, first = loan.disbursement_date, loan.first_payment_date
    if paid_out is not None and first is not None and paid_out > first:
        errors.add(
            "first_payment_date",
            _(
                "The first payment (%(first)s) is before the money was paid out (%(paid)s). "
                "Move the first payment to %(paid)s or later, or correct the disbursement date."
            )
            % {"first": _date(first), "paid": _date(paid_out)},
            "finance.loan.first_payment_before_disbursement",
        )


def _frequency(loan: Loan, errors: _Errors) -> None:
    from .models import PAYMENTS_PER_YEAR, PaymentFrequency, PaymentType

    if is_revolving(loan):
        return
    if loan.term_months is None:
        if loan.payment_type != PaymentType.CUSTOM:
            errors.add(
                "term_months",
                _(
                    "Enter the term in months (for example 60). A loan without a fixed term "
                    "needs a custom payment, or is a revolving line of credit."
                ),
                "finance.loan.term_required",
            )
        return
    months = loan.amortisation_period_months
    if not months or loan.payment_frequency not in PAYMENTS_PER_YEAR:
        return
    per_year = PAYMENTS_PER_YEAR[loan.payment_frequency]
    if months * per_year % 12:
        step = term_multiple(per_year)
        field = "amortisation_months" if loan.amortisation_months else "term_months"
        errors.add(
            field,
            _(
                "%(frequency)s payments over %(months)d months come to %(count)s payments, not a "
                "whole number. Choose a period that is a multiple of %(step)d months, or another "
                "payment frequency."
            )
            % {
                "frequency": str(PaymentFrequency(loan.payment_frequency).label),
                "months": months,
                "count": f"{Decimal(months * per_year) / 12:.2f}",
                "step": step,
            },
            "finance.loan.term_not_whole",
        )


def is_revolving(loan: Loan) -> bool:
    return bool(getattr(loan, "is_revolving", False))


def _combinations(loan: Loan, errors: _Errors) -> None:
    from .models import Compounding, PaymentType

    if loan.payment_type == PaymentType.INTEREST_ONLY and loan.balloon_amount:
        errors.add(
            "balloon_amount",
            _(
                "An interest-only loan repays the whole amount with the last payment, so it has "
                "no separate balloon. Leave the balloon empty, or choose blended payments with a "
                "balloon."
            ),
            "finance.loan.balloon_interest_only",
        )
    if getattr(loan, "daily_balance_basis", False) and loan.compounding not in (
        Compounding.DAILY,
        Compounding.SIMPLE,
    ):
        errors.add(
            "compounding",
            _(
                "Interest on the daily balance compounds daily or not at all, not %(compounding)s. "
                "Choose Daily or Simple compounding, or turn off daily-balance interest."
            )
            % {"compounding": str(Compounding(loan.compounding).label).lower()},
            "finance.loan.daily_basis_compounding",
        )
    if is_revolving(loan) and loan.payment_type in (
        PaymentType.BLENDED,
        PaymentType.FIXED_PRINCIPAL,
    ):
        errors.add(
            "payment_type",
            _(
                "A revolving line of credit isn't paid down on a fixed schedule. Choose interest "
                "only or a custom payment, or turn off revolving for a fixed-term loan."
            ),
            "finance.loan.revolving_payment_type",
        )


def _links(loan: Loan, errors: _Errors) -> None:
    from numo9.ledger.models import AccountType

    organisation_id = loan.organisation_id
    contact = loan.contact if loan.contact_id is not None else None
    if contact is not None and (
        contact.organisation_id != organisation_id or contact.deleted_at is not None
    ):
        errors.add(
            "contact",
            _("Choose a contact of this organisation."),
            "finance.loan.contact_other_organisation",
        )
    borrowed = loan.is_borrowed
    wanted = {
        "loan_account": (
            (AccountType.LIABILITY,) if borrowed else (AccountType.ASSET,),
            _("The loan account of a borrowed loan is a liability account.")
            if borrowed
            else _("The loan account of a loan you lent is an asset (receivable) account."),
        ),
        "interest_account": (
            (AccountType.EXPENSE,) if borrowed else (AccountType.REVENUE,),
            _("Interest on a borrowed loan goes to an expense account.")
            if borrowed
            else _("Interest on a loan you lent goes to a revenue account."),
        ),
        "accrued_interest_account": (
            (AccountType.LIABILITY,) if borrowed else (AccountType.ASSET,),
            _("Accrued interest on a borrowed loan is a liability account.")
            if borrowed
            else _("Accrued interest on a loan you lent is an asset account."),
        ),
    }
    for field, (types, message) in wanted.items():
        account = getattr(loan, field) if getattr(loan, f"{field}_id") is not None else None
        if account is None:
            continue
        if account.organisation_id != organisation_id:
            errors.add(field, _("Choose an account of this organisation."), "finance.loan.account")
        elif account.type not in types:
            errors.add(
                field,
                _("%(account)s is of type %(type)s. %(rule)s")
                % {
                    "account": str(account),
                    "type": str(AccountType(account.type).label),
                    "rule": message,
                },
                "finance.loan.account_type",
            )
    bank = loan.bank_account if loan.bank_account_id is not None else None
    if bank is not None and (bank.organisation_id != organisation_id or not bank.is_bank):
        errors.add(
            "bank_account",
            _("%(account)s isn't a bank account. Choose the bank account payments come from.")
            % {"account": str(bank)},
            "finance.loan.bank_account",
        )


# ---- rate changes and fees ------------------------------------------------------------------


def validate_rate_change(change: LoanRateChange) -> None:
    errors = _Errors()
    if change.new_rate is None or change.new_rate < 0 or change.new_rate > MAX_RATE:
        errors.add(
            "new_rate",
            _("Enter the new yearly rate as a percentage from 0 to 100, for example 7.25."),
            "finance.rate_change.rate_range",
        )
    if not (change.reason or "").strip():
        errors.add(
            "reason",
            _("Say why the rate changes (the lender's notice, a prime rate change…)."),
            "finance.rate_change.reason_required",
        )
    loan = change.loan
    start = loan.disbursement_date or loan.first_payment_date
    if change.effective_date and start is not None and change.effective_date < start:
        errors.add(
            "effective_date",
            _(
                "The rate change (%(date)s) is before the loan started (%(start)s). Choose "
                "%(start)s or later."
            )
            % {"date": _date(change.effective_date), "start": _date(start)},
            "finance.rate_change.before_start",
        )
    errors.raise_if_any()


def validate_fee(fee: LoanFee) -> None:
    errors = _Errors()
    if not (fee.description or "").strip():
        errors.add(
            "description",
            _("Name the fee (for example Documentation fee)."),
            "finance.fee.description_required",
        )
    if fee.amount is None or fee.amount <= 0:
        errors.add(
            "amount", _("Enter the fee's amount, above zero."), "finance.fee.amount_required"
        )
    errors.raise_if_any()


def errors_of(error: ValidationError) -> dict[str, list[str]]:
    """``{field: [code, …]}`` — for tests and API answers."""
    found: dict[str, list[str]] = {}
    for field, items in getattr(error, "error_dict", {}).items():
        found[field] = [str(item.code) for item in items]
    return found


def messages_of(error: ValidationError) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for field, items in getattr(error, "error_dict", {}).items():
        found[field] = [str(m) for item in items for m in item.messages]
    return found
