"""Finance module models (FN-01): the loan register.

``Loan`` (FN-01-T03) — one financing arrangement of the organisation, with its contractual terms
and its ledger accounts. The conventions behind every number are ADR-0010 (the plan's
"ADR-007 loan engine"); the schedule engine of FN-02 reads exactly these fields:

- ``type`` (``LoanType``: vehicle, equipment, term, line of credit, shareholder, lease-type
  financing, mortgage) and ``direction`` (``LoanDirection``: borrowed — a liability — or lent —
  a receivable). ``is_shareholder_loan`` (type shareholder) tags the loan for the tax-book
  reports (FN-05);
- ``contact`` — the lender (borrowed) or the borrower (lent), a ``contacts.Contact``;
  ``reference`` — the contract number (searchable); ``name`` — optional label (default
  "<type> — <contact>");
- ``currency`` — ISO 4217, CAD by default (a foreign-currency loan waits for R-02 to post);
- ``principal`` — the amount financed, 2 decimals, above zero;
- ``nominal_annual_rate`` — the **nominal** annual rate as a **percentage** with 4 decimals
  (``6.9900`` = 6.99 %), never an effective rate or an APR. The FN-02 engine
  (``numo9.finance.schedule``) works with the fraction ``j = nominal_annual_rate / 100``
  (``Decimal("0.0699")``) — ``annual_rate_fraction``; ``rate_type`` fixed or
  variable (variable loans record their changes as ``LoanRateChange`` rows, FN-01-T04);
- ``compounding`` (``Compounding``: monthly 12, semi-annual 2, annual 1, daily 365, simple —
  ``COMPOUNDING_PER_YEAR``) and ``payment_frequency`` (``PaymentFrequency``: weekly 52,
  bi-weekly 26, semi-monthly 24 — the 15th and the last day, monthly 12, quarterly 4, annual 1
  — ``PAYMENTS_PER_YEAR``). The choice values are the engine's own enum values, so a field is
  passed to the engine as it is; the engine turns them into the effective periodic rate
  ``(1 + j/m)^(m/p) − 1`` (simple: ``j/p``);
- ``term_months`` — the contract (renewal) term; ``amortisation_months`` — the amortization
  period when longer (a 25-year mortgage on a 5-year term), empty = the term;
  ``number_of_payments`` = amortization months × p / 12 (a whole number, FN-01-T05);
- ``payment_type`` (``PaymentType``: blended — annuity, fixed principal, interest-only, custom)
  and ``payment_amount`` — the lender's stated payment (custom; otherwise computed by FN-02);
- ``balloon_amount`` — residual paid with the last payment (empty = none; below the principal);
- ``disbursement_date`` (money paid out) and ``first_payment_date``; the disbursement is on or
  before the first payment;
- ``roll_to_business_day`` — payment dates on a weekend or holiday move to the next business
  day (interest follows the actual date only for daily-basis loans, ADR-0010 §3);
- ``rate_change_basis`` (``RateChangeBasis``: from the next period, or split by days) — how a
  rate change in the middle of a period is applied (ADR-0010 §4);
- ``security_note`` — the security / collateral as text;
- ledger links (C-01 accounts, set by the provisioner of FN-01-T06): ``loan_account`` — the
  liability (borrowed) or receivable (lent) sub-account of this loan; ``interest_account`` —
  interest expense (borrowed) or income (lent); ``accrued_interest_account``; ``bank_account``
  — the bank account payments come from (or go to);
- ``status`` (``LoanStatus``): draft → active → paid off / refinanced / written off
  (``TRANSITIONS``; the service with guards and audit is FN-01-T10). Terms are editable only in
  draft; an active loan changes through events (FN-02).

Every row is organisation-owned (row-level security), audited (field diffs) and soft-deleted.

``LoanScheduleVersion`` / ``LoanScheduleLine`` (FN-02-T03) store the amortisation schedule: one
active version per loan, a new version per recalculation, posted lines immutable; the line table
is hash-partitioned by organisation like the journal lines.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

MONEY_DIGITS, MONEY_PLACES = 18, 2
RATE_DIGITS, RATE_PLACES = 7, 4  # a percentage: 0.0000 … 999.9999
ZERO = Decimal("0.00")


class LoanType(models.TextChoices):
    VEHICLE = "vehicle", _("Vehicle loan")
    EQUIPMENT = "equipment", _("Equipment loan")
    TERM = "term", _("Term loan")
    LINE_OF_CREDIT = "line_of_credit", _("Line of credit")
    SHAREHOLDER = "shareholder", _("Shareholder loan")
    LEASE_FINANCING = "lease_financing", _("Lease-type financing")
    MORTGAGE = "mortgage", _("Mortgage")


class LoanDirection(models.TextChoices):
    """Borrowed: the organisation owes the money (a liability). Lent: it is owed (a receivable)."""

    BORROWED = "borrowed", _("Borrowed")
    LENT = "lent", _("Lent")


class RateType(models.TextChoices):
    FIXED = "fixed", _("Fixed")
    VARIABLE = "variable", _("Variable")


class Compounding(models.TextChoices):
    MONTHLY = "monthly", _("Monthly")
    SEMI_ANNUAL = "semi_annual", _("Semi-annual")
    ANNUAL = "annual", _("Annual")
    DAILY = "daily", _("Daily")
    SIMPLE = "simple", _("Simple (no compounding)")


#: m — compounding periods per year (ADR-0010 §1); simple interest has none.
COMPOUNDING_PER_YEAR: dict[str, int | None] = {
    Compounding.MONTHLY: 12,
    Compounding.SEMI_ANNUAL: 2,
    Compounding.ANNUAL: 1,
    Compounding.DAILY: 365,
    Compounding.SIMPLE: None,
}


class PaymentFrequency(models.TextChoices):
    WEEKLY = "weekly", _("Weekly")
    BI_WEEKLY = "bi_weekly", _("Every two weeks")
    SEMI_MONTHLY = "semi_monthly", _("Twice a month")
    MONTHLY = "monthly", _("Monthly")
    QUARTERLY = "quarterly", _("Quarterly")
    ANNUAL = "annual", _("Yearly")


#: p — payments per year (ADR-0010 §1).
PAYMENTS_PER_YEAR: dict[str, int] = {
    PaymentFrequency.WEEKLY: 52,
    PaymentFrequency.BI_WEEKLY: 26,
    PaymentFrequency.SEMI_MONTHLY: 24,
    PaymentFrequency.MONTHLY: 12,
    PaymentFrequency.QUARTERLY: 4,
    PaymentFrequency.ANNUAL: 1,
}


class PaymentType(models.TextChoices):
    BLENDED = "blended", _("Blended (principal and interest)")
    FIXED_PRINCIPAL = "fixed_principal", _("Fixed principal plus interest")
    INTEREST_ONLY = "interest_only", _("Interest only")
    CUSTOM = "custom", _("Custom payment")


class RateChangeBasis(models.TextChoices):
    """How a rate change inside a payment period applies (ADR-0010 §4)."""

    NEXT_PERIOD = "next_period", _("From the next period")
    SPLIT_BY_DAYS = "split_by_days", _("Split the period by days")


class LoanStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    ACTIVE = "active", _("Active")
    PAID_OFF = "paid_off", _("Paid off")
    REFINANCED = "refinanced", _("Refinanced")
    WRITTEN_OFF = "written_off", _("Written off")


#: The status machine (FN-01-T10): the statuses each status may move to.
TRANSITIONS: dict[str, frozenset[str]] = {
    LoanStatus.DRAFT: frozenset({LoanStatus.ACTIVE}),
    LoanStatus.ACTIVE: frozenset(
        {LoanStatus.PAID_OFF, LoanStatus.REFINANCED, LoanStatus.WRITTEN_OFF}
    ),
    LoanStatus.PAID_OFF: frozenset(),
    LoanStatus.REFINANCED: frozenset(),
    LoanStatus.WRITTEN_OFF: frozenset(),
}

#: Statuses in which the loan is over (no more payments).
CLOSED_STATUSES: frozenset[str] = frozenset(
    {LoanStatus.PAID_OFF, LoanStatus.REFINANCED, LoanStatus.WRITTEN_OFF}
)


class PostingMode(models.TextChoices):
    """How a loan's scheduled payments post (FN-03-T05): by the daily job on the payment date,
    when the bank line is matched (the default: the bank decides the date and the amount), or only
    when someone confirms ("Post now")."""

    AUTO = "auto", _("Automatically on the payment date")
    BANK_MATCH = "bank_match", _("When the bank line is matched")
    MANUAL = "manual", _("Only when someone confirms")


class OpeningSource(models.TextChoices):
    """How an existing loan's opening balance entered the books (FN-01-T08)."""

    CONVERSION = "conversion", _("Conversion balances")
    POSTED = "posted", _("Opening entry posted")
    LINKED = "linked", _("Existing entry linked")


def _account_fk(verbose: Any, help_text: Any) -> Any:
    return models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=verbose,
        help_text=help_text,
    )


class Loan(AuditedModel, OrgOwnedModel):
    """A loan of the organisation (module docstring)."""

    type = models.CharField(
        _("loan type"), max_length=20, choices=LoanType.choices, default=LoanType.TERM
    )
    direction = models.CharField(
        _("direction"),
        max_length=10,
        choices=LoanDirection.choices,
        default=LoanDirection.BORROWED,
    )
    contact = models.ForeignKey(
        "contacts.Contact",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("lender or borrower"),
    )
    reference = models.CharField(
        _("reference"), max_length=60, blank=True, help_text=_("The contract or loan number.")
    )
    name = models.CharField(_("name"), max_length=120, blank=True)
    currency = models.CharField(_("currency"), max_length=3, default="CAD")
    principal = models.DecimalField(
        _("amount"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES
    )
    nominal_annual_rate = models.DecimalField(
        _("annual interest rate (%)"),
        max_digits=RATE_DIGITS,
        decimal_places=RATE_PLACES,
        default=Decimal("0.0000"),
        help_text=_("The nominal annual rate as a percentage, e.g. 6.99."),
    )
    rate_type = models.CharField(
        _("rate type"), max_length=10, choices=RateType.choices, default=RateType.FIXED
    )
    compounding = models.CharField(
        _("compounding"), max_length=12, choices=Compounding.choices, default=Compounding.MONTHLY
    )
    payment_frequency = models.CharField(
        _("payment frequency"),
        max_length=12,
        choices=PaymentFrequency.choices,
        default=PaymentFrequency.MONTHLY,
    )
    term_months = models.PositiveSmallIntegerField(_("term (months)"), null=True, blank=True)
    amortisation_months = models.PositiveSmallIntegerField(
        _("amortization (months)"),
        null=True,
        blank=True,
        help_text=_("When longer than the term, e.g. 300 months on a 60-month mortgage term."),
    )
    payment_type = models.CharField(
        _("payment type"), max_length=16, choices=PaymentType.choices, default=PaymentType.BLENDED
    )
    payment_amount = models.DecimalField(
        _("payment amount"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        null=True,
        blank=True,
        help_text=_("The lender's stated payment, for a custom payment."),
    )
    balloon_amount = models.DecimalField(
        _("balloon / residual"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        null=True,
        blank=True,
    )
    disbursement_date = models.DateField(_("disbursement date"), null=True, blank=True)
    first_payment_date = models.DateField(_("first payment date"), null=True, blank=True)
    roll_to_business_day = models.BooleanField(
        _("roll payments to the next business day"), default=False
    )
    rate_change_basis = models.CharField(
        _("rate change applies"),
        max_length=16,
        choices=RateChangeBasis.choices,
        default=RateChangeBasis.NEXT_PERIOD,
    )
    security_note = models.TextField(_("security / collateral"), blank=True)
    loan_account = _account_fk(
        _("loan account"), _("The liability (borrowed) or receivable (lent) account of this loan.")
    )
    interest_account = _account_fk(
        _("interest account"), _("Interest expense (borrowed) or interest income (lent).")
    )
    accrued_interest_account = _account_fk(_("accrued interest account"), "")
    bank_account = _account_fk(
        _("bank account"), _("The bank account payments come from or go to.")
    )
    status = models.CharField(
        _("status"), max_length=12, choices=LoanStatus.choices, default=LoanStatus.DRAFT
    )
    #: The financed asset (FN-01-T12): the public id of the I-01 asset the loan financed — a
    #: nullable placeholder until Fixed assets merges (``numo9.finance.assets``), then replaced by
    #: a nullable foreign key filled from it.
    financed_asset_ref = models.UUIDField(
        _("financed asset"),
        null=True,
        blank=True,
        help_text=_("The fixed asset this loan financed (available with Fixed assets)."),
    )
    #: Status changes (FN-01-T10, ``numo9.finance.status``): when and why the status last
    #: changed; ``archived_at`` — hidden from the list, only with nothing owed.
    status_changed_at = models.DateTimeField(_("status changed at"), null=True, blank=True)
    status_reason = models.CharField(_("reason"), max_length=500, blank=True, db_default="")
    archived_at = models.DateTimeField(_("archived at"), null=True, blank=True)
    #: The disbursement (FN-01-T07): the posted entry that put the principal on the loan account —
    #: posted by Numo9 or an existing entry linked to it — and where the money went (the bank,
    #: or a dealer / clearing account). One loan, one disbursement entry: never posted twice.
    disbursement_entry = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("disbursement entry"),
    )
    disbursement_linked = models.BooleanField(
        _("disbursement linked to an existing entry"), default=False, db_default=False
    )
    disbursement_account = _account_fk(
        _("disbursed to"), _("The bank, dealer or clearing account the money went to.")
    )
    #: Revolving line of credit (FN-01-T09): money is drawn and repaid as ``LoanEvent`` rows; for
    #: a revolving loan ``principal`` is the **credit limit** (never disbursed at once).
    #: ``daily_balance_basis``: interest on the end-of-day balance, actual/365 (ADR-0010 §1).
    is_revolving = models.BooleanField(_("revolving"), default=False, db_default=False)
    daily_balance_basis = models.BooleanField(
        _("interest on the daily balance"), default=False, db_default=False
    )
    #: An existing loan entering Numo9 mid-life (FN-01-T08): what was still owed on a date, the
    #: next payment and the payments left; the opening balance enters the books through the
    #: conversion balances (C-05) when the date is before the conversion date, otherwise it is
    #: posted from an offset account or linked to an entry that holds it (``opening_source``).
    is_existing = models.BooleanField(_("existing loan"), default=False, db_default=False)
    opening_balance = models.DecimalField(
        _("balance owed"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        null=True,
        blank=True,
    )
    opening_balance_date = models.DateField(_("balance as at"), null=True, blank=True)
    next_payment_date = models.DateField(_("next payment date"), null=True, blank=True)
    remaining_payments = models.PositiveSmallIntegerField(_("payments left"), null=True, blank=True)
    opening_source = models.CharField(
        _("opening balance recorded by"),
        max_length=12,
        choices=OpeningSource.choices,
        blank=True,
        default="",
        db_default="",
    )
    opening_entry = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("opening entry"),
    )
    #: Automatic posting (FN-03-T05): how its scheduled payments post (``PostingMode``) — a
    #: setting, not a term: it may change while the loan is active.
    posting_mode = models.CharField(
        _("payments post"),
        max_length=12,
        choices=PostingMode.choices,
        default=PostingMode.BANK_MATCH,
        db_default=PostingMode.BANK_MATCH,
    )
    #: Missed payments (FN-03-T09): a scheduled payment not posted ``overdue_grace_days`` days
    #: after its date is overdue (the accountants are told once); ``late_fee_amount`` — the
    #: lender's late fee, added as a fee line when an overdue payment posts (empty = none).
    overdue_grace_days = models.PositiveSmallIntegerField(
        _("overdue after (days)"), default=5, db_default=5
    )
    late_fee_amount = models.DecimalField(
        _("late fee"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ("-created_at", "pk")
        verbose_name = _("loan")
        verbose_name_plural = _("loans")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(type__in=LoanType.values), name="finance_loan_type_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(direction__in=LoanDirection.values),
                name="finance_loan_direction_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=LoanStatus.values), name="finance_loan_status_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(compounding__in=Compounding.values),
                name="finance_loan_compounding_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(payment_frequency__in=PaymentFrequency.values),
                name="finance_loan_frequency_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(payment_type__in=PaymentType.values),
                name="finance_loan_payment_type_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(principal__gt=0), name="finance_loan_principal_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(nominal_annual_rate__gte=0),
                name="finance_loan_rate_not_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(term_months__isnull=True) | models.Q(term_months__gte=1),
                name="finance_loan_term_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(balloon_amount__isnull=True)
                | (
                    models.Q(balloon_amount__gte=0)
                    & models.Q(balloon_amount__lt=models.F("principal"))
                ),
                name="finance_loan_balloon_below_principal",
            ),
            models.CheckConstraint(
                condition=models.Q(disbursement_date__isnull=True)
                | models.Q(first_payment_date__isnull=True)
                | models.Q(disbursement_date__lte=models.F("first_payment_date")),
                name="finance_loan_disbursed_before_first_payment",
            ),
            models.CheckConstraint(
                condition=models.Q(opening_source__in=["", *OpeningSource.values]),
                name="finance_loan_opening_source_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(posting_mode__in=PostingMode.values),
                name="finance_loan_posting_mode_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(late_fee_amount__isnull=True) | models.Q(late_fee_amount__gte=0),
                name="finance_loan_late_fee_not_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(opening_balance__isnull=True) | models.Q(opening_balance__gt=0),
                name="finance_loan_opening_balance_positive",
            ),
            models.UniqueConstraint(
                fields=("disbursement_entry",),
                condition=models.Q(disbursement_entry__isnull=False, deleted_at__isnull=True),
                name="finance_loan_one_loan_per_disbursement",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "status"), name="finance_loan_status_idx"),
            models.Index(fields=("organisation", "reference"), name="finance_loan_reference_idx"),
        ]

    def __str__(self) -> str:
        return self.label

    def save(self, *args: Any, **kwargs: Any) -> None:
        from .status import check_terms_locked

        check_terms_locked(self)
        super().save(*args, **kwargs)

    def clean(self) -> None:
        """Every rule of FN-01-T05 (``numo9.finance.validation``), all problems at once."""
        from .validation import validate_loan

        validate_loan(self)

    # ---- derived -------------------------------------------------------------------------

    @property
    def label(self) -> str:
        """The loan's name, else "<type> — <lender>" ("Vehicle loan — RBC Royal Bank")."""
        if self.name:
            return self.name
        kind = str(LoanType(self.type).label)
        contact = self.contact.display_name if self.contact is not None else ""
        return f"{kind} — {contact}" if contact else kind

    @property
    def is_shareholder_loan(self) -> bool:
        """Tagged for the tax-book reports (FN-05)."""
        return self.type == LoanType.SHAREHOLDER

    @property
    def is_borrowed(self) -> bool:
        return self.direction == LoanDirection.BORROWED

    @property
    def is_draft(self) -> bool:
        return self.status == LoanStatus.DRAFT

    @property
    def annual_rate_fraction(self) -> Decimal:
        """``j`` for the FN-02 engine: the stored percentage / 100 (6.99 → 0.0699)."""
        return self.nominal_annual_rate / Decimal(100)

    @property
    def payments_per_year(self) -> int:
        return PAYMENTS_PER_YEAR[self.payment_frequency]

    @property
    def amortisation_period_months(self) -> int | None:
        """The schedule's horizon: the amortization period, else the term."""
        return self.amortisation_months or self.term_months

    @property
    def number_of_payments(self) -> int | None:
        """Payments over the amortization period, or None when it isn't a whole number (or the
        loan has no term) — FN-01-T05 refuses the former."""
        months = self.amortisation_period_months
        if not months:
            return None
        count, rest = divmod(months * self.payments_per_year, 12)
        return count if rest == 0 else None


# ---- rate changes and fees (FN-01-T04) -----------------------------------------------------


class LoanRateChange(AuditedModel, OrgOwnedModel):
    """A change of a variable loan's rate (or a renegotiated fixed rate) from a date.

    ``new_rate`` is the nominal annual percentage from ``effective_date`` on, ``reason`` says why
    (the lender's notice, prime moved…). How the change applies inside the period it falls in is
    the loan's ``rate_change_basis`` (ADR-0010 §4); FN-02's recalculation turns each change into a
    new schedule version. One change per loan and day."""

    loan = models.ForeignKey(
        Loan, on_delete=models.PROTECT, related_name="rate_changes", verbose_name=_("loan")
    )
    effective_date = models.DateField(_("effective date"))
    new_rate = models.DecimalField(
        _("new annual rate (%)"), max_digits=RATE_DIGITS, decimal_places=RATE_PLACES
    )
    reason = models.CharField(_("reason"), max_length=500)

    class Meta:
        ordering = ("loan", "effective_date", "pk")
        verbose_name = _("loan rate change")
        verbose_name_plural = _("loan rate changes")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(new_rate__gte=0), name="finance_rate_change_not_negative"
            ),
            models.CheckConstraint(
                condition=~models.Q(reason=""), name="finance_rate_change_reason"
            ),
            models.UniqueConstraint(
                fields=("loan", "effective_date"),
                condition=models.Q(deleted_at__isnull=True),
                name="finance_rate_change_one_per_day",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.loan} · {self.new_rate} % from {self.effective_date.isoformat()}"

    def clean(self) -> None:
        from .validation import validate_rate_change

        validate_rate_change(self)


class FeeTreatment(models.TextChoices):
    """A fee added to the amount financed (capitalised) or charged as an expense on its date."""

    CAPITALISE = "capitalise", _("Add to the loan")
    EXPENSE = "expense", _("Expense it")


class LoanFee(AuditedModel, OrgOwnedModel):
    """A fee of the loan (documentation, registration, broker…), ADR-0010 §6: a *capitalised*
    fee joins the amount financed (and the schedule's principal); an *expensed* fee is charged to
    the interest expense account on its date and leaves the schedule alone."""

    loan = models.ForeignKey(
        Loan, on_delete=models.PROTECT, related_name="fees", verbose_name=_("loan")
    )
    description = models.CharField(_("description"), max_length=200)
    amount = models.DecimalField(_("amount"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES)
    treatment = models.CharField(
        _("treatment"), max_length=12, choices=FeeTreatment.choices, default=FeeTreatment.EXPENSE
    )
    date = models.DateField(_("date"))

    class Meta:
        ordering = ("loan", "date", "pk")
        verbose_name = _("loan fee")
        verbose_name_plural = _("loan fees")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="finance_fee_amount_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(treatment__in=FeeTreatment.values),
                name="finance_fee_treatment_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(description=""), name="finance_fee_description"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.description} · {self.amount}"

    def clean(self) -> None:
        from .validation import validate_fee

        validate_fee(self)


# ---- revolving line of credit events (FN-01-T09) ------------------------------------------


class LoanEventKind(models.TextChoices):
    DRAW = "draw", _("Draw")
    REPAYMENT = "repayment", _("Repayment")


class LoanEvent(AuditedModel, OrgOwnedModel):
    """A draw on or a repayment of a revolving line of credit, posted once (``entry``): a draw
    is Dr bank / Cr the loan account (the balance owed goes up), a repayment Dr the loan account
    / Cr bank (it goes down). FN-02's daily-balance interest reads the balance day by day from
    these rows (actual/365 on end-of-day balances)."""

    loan = models.ForeignKey(
        Loan, on_delete=models.PROTECT, related_name="events", verbose_name=_("loan")
    )
    kind = models.CharField(_("kind"), max_length=10, choices=LoanEventKind.choices)
    date = models.DateField(_("date"))
    amount = models.DecimalField(_("amount"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES)
    account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=_("bank account"),
    )
    memo = models.CharField(_("memo"), max_length=200, blank=True)
    entry = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("journal entry"),
    )

    class Meta:
        ordering = ("loan", "date", "pk")
        verbose_name = _("loan event")
        verbose_name_plural = _("loan events")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="finance_event_amount_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(kind__in=LoanEventKind.values), name="finance_event_kind_valid"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("loan", "date"), name="finance_event_loan_date_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} {self.amount} · {self.date.isoformat()}"

    @property
    def signed_amount(self) -> Decimal:
        """What the event adds to the balance owed: + a draw, − a repayment."""
        return self.amount if self.kind == LoanEventKind.DRAW else -self.amount


# ---- amortisation schedules (FN-02-T03) ----------------------------------------------------


class LoanScheduleVersion(AuditedModel, OrgOwnedModel):
    """One amortisation schedule of a loan (FN-02-T03, ADR-0010 §5).

    Every calculation of the schedule — the first one and every recalculation (rate change,
    extra payment, payment holiday, restructure, FN-02-T10) — is a **new version** with its
    ``reason``; versions are never rewritten, so the schedule each posting was made from stays
    readable. ``version`` counts from 1 per loan (``finance_schedule_version_unique``) and exactly
    one version per loan is ``active`` (``finance_schedule_one_active``, partial unique). The
    creation is audited (``finance.loanscheduleversion.created``: version, reason, who).
    ``numo9.finance.versions.create_version`` stores an engine ``Schedule`` as the next version.
    """

    loan = models.ForeignKey(
        Loan, on_delete=models.PROTECT, related_name="schedule_versions", verbose_name=_("loan")
    )
    version = models.PositiveIntegerField(_("version"))
    reason = models.CharField(_("reason"), max_length=500)
    active = models.BooleanField(_("active"), default=True)

    class Meta:
        ordering = ("loan", "version")
        verbose_name = _("loan schedule version")
        verbose_name_plural = _("loan schedule versions")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("loan", "version"), name="finance_schedule_version_unique"
            ),
            models.UniqueConstraint(
                fields=("loan",),
                condition=models.Q(active=True),
                name="finance_schedule_one_active",
            ),
            models.CheckConstraint(
                condition=models.Q(version__gte=1), name="finance_schedule_version_positive"
            ),
            models.CheckConstraint(
                condition=~models.Q(reason=""), name="finance_schedule_version_reason"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.loan} · v{self.version}"


class ScheduleLineStatus(models.TextChoices):
    SCHEDULED = "scheduled", _("Scheduled")
    POSTED = "posted", _("Posted")
    SKIPPED = "skipped", _("Skipped")


class ScheduleLineLocked(ValidationError):
    """A posted schedule line can't change (ADR-0010 §5); the database refuses it too."""


def _line_locked_error(n: int) -> ScheduleLineLocked:
    return ScheduleLineLocked(
        _(
            "Payment %(n)s is posted: it can't be changed or deleted. Reverse its journal, "
            "then recalculate the schedule."
        ),
        code="finance.schedule.line_posted",
        params={"n": n},
    )


class LoanScheduleLine(OrgOwnedModel):
    """One payment of a schedule version (FN-02-T03, ADR-0010 §2, §5).

    ``n`` (1, 2, …; unique per version), ``due`` (the contractual date) and ``date`` (the payment
    date: ``due`` rolled forward to a business day when the loan says so, never earlier), then the
    money columns of the engine's ``ScheduleLine`` — ``opening``, ``payment``, ``interest``,
    ``principal``, ``closing``, ``cumulative_interest`` — each ``numeric(18, 2)`` rounded by the
    engine. ``status``: scheduled, posted (``posted_journal`` is the FN-03 entry — set exactly
    when posted) or skipped (a payment holiday).

    **Posted lines are immutable**: the model refuses to save or delete a line stored as posted,
    and the trigger ``finance_loanscheduleline_posted_immutable`` refuses ``UPDATE`` / ``DELETE``
    of such a row at the database (raw SQL and bulk updates included). A recalculation copies
    posted lines into the new version unchanged (FN-02-T10). Scheduled → posted is allowed.

    Like ``ledger_journalline`` the table is **hash-partitioned by organisation** (16 partitions,
    ``numo9.finance.partitions``): primary key ``(organisation, id)``, ``id`` from the sequence
    ``finance_loanscheduleline_id_seq``; ``organisation`` repeats the version's. No public id,
    creator or soft delete of its own (the version's are used) and not audited line by line (the
    version's creation event stands for its lines).
    """

    pk = models.CompositePrimaryKey("organisation", "id")
    id = models.BigIntegerField(
        _("line ID"),
        editable=False,
        db_default=models.Func(models.Value("finance_loanscheduleline_id_seq"), function="nextval"),
    )
    version = models.ForeignKey(
        LoanScheduleVersion,
        on_delete=models.PROTECT,
        related_name="lines",
        verbose_name=_("schedule version"),
    )
    n = models.PositiveSmallIntegerField(_("payment number"))
    due = models.DateField(_("due date"))
    date = models.DateField(_("payment date"))
    opening = models.DecimalField(
        _("opening balance"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES
    )
    payment = models.DecimalField(
        _("payment"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES
    )
    interest = models.DecimalField(
        _("interest"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES
    )
    principal = models.DecimalField(
        _("principal"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES
    )
    closing = models.DecimalField(
        _("closing balance"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES
    )
    cumulative_interest = models.DecimalField(
        _("cumulative interest"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES
    )
    #: The extra / early repayment paid with this payment (part of ``payment``, all principal;
    #: FN-02-T10 events) — 0 for a regular payment.
    extra = models.DecimalField(
        _("extra payment"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        default=ZERO,
        db_default=ZERO,
    )
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=ScheduleLineStatus.choices,
        default=ScheduleLineStatus.SCHEDULED,
    )
    posted_journal = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        db_index=False,
        verbose_name=_("posted journal"),
    )

    public_id = None  # type: ignore[assignment]
    created_by = None
    deleted_at = None

    class Meta:
        ordering = ("version_id", "n")
        verbose_name = _("loan schedule line")
        verbose_name_plural = _("loan schedule lines")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            # Includes the partition key (a unique constraint of a partitioned table must).
            models.UniqueConstraint(
                fields=("organisation", "version", "n"), name="finance_schedule_line_n_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(n__gte=1), name="finance_schedule_line_n_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(date__gte=models.F("due")),
                name="finance_schedule_line_date_on_or_after_due",
            ),
            models.CheckConstraint(
                condition=models.Q(payment__gte=0, interest__gte=0),
                name="finance_schedule_line_amounts_not_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=ScheduleLineStatus.values),
                name="finance_schedule_line_status_valid",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(status=ScheduleLineStatus.POSTED, posted_journal__isnull=False)
                    | (
                        ~models.Q(status=ScheduleLineStatus.POSTED)
                        & models.Q(posted_journal__isnull=True)
                    )
                ),
                name="finance_schedule_line_journal_when_posted",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            # The schedule line a posted journal came from (FN-03 reversal, drill-down).
            models.Index(
                fields=("organisation", "posted_journal"),
                name="finance_schedule_line_jnl_idx",
                condition=models.Q(posted_journal__isnull=False),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.version_id}/{self.n} {self.date.isoformat()} {self.payment}"

    # ---- posted lines are immutable (ADR-0010 §5) -------------------------------------------

    def _stored_status(self) -> str | None:
        if self._state.adding or self.id is None or not self.organisation_id:
            return None
        status: str | None = (
            type(self)
            ._base_manager.filter(organisation_id=self.organisation_id, id=self.id)
            .values_list("status", flat=True)
            .first()
        )
        return status

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.version_id is not None and not self.organisation_id:
            self.organisation_id = self.version.organisation_id
        if self._stored_status() == ScheduleLineStatus.POSTED:
            raise _line_locked_error(self.n)
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        if self._stored_status() == ScheduleLineStatus.POSTED:
            raise _line_locked_error(self.n)
        return super().delete(*args, **kwargs)


# ---- recalculation events (FN-02-T10) -------------------------------------------------------


class ScheduleEventKind(models.TextChoices):
    RATE_CHANGE = "rate_change", _("Rate change")
    EXTRA_PAYMENT = "extra_payment", _("Extra payment")
    PAYMENT_HOLIDAY = "payment_holiday", _("Payment holiday")
    RESTRUCTURE = "restructure", _("Restructure")


class LoanScheduleEvent(AuditedModel, OrgOwnedModel):
    """A recalculation event of a loan's schedule (FN-02-T10, ADR-0010 §4–§5): what changed, from
    which payment (``from_n``, fixed when recorded so replaying the events later changes exactly
    the same payments) and the schedule version it created (``version``).

    - rate change: ``new_rate`` (nominal annual %) from ``date``; the matching ``LoanRateChange``
      of the loan's timeline is ``rate_change``;
    - extra payment: ``amount`` paid to principal with payment ``from_n`` (``recurring``: with
      every payment from then on, up to ``until``);
    - payment holiday: ``payments`` payments skipped from ``from_n``;
    - restructure: from ``from_n``, any of ``new_rate``, ``payments`` (remaining payments),
      ``payment_type``, ``payment_amount``.

    The engine (``numo9.finance.schedule``) replays every event of a loan in date order when it
    regenerates the lines after the kept (dated-before and posted) ones."""

    loan = models.ForeignKey(
        Loan, on_delete=models.PROTECT, related_name="schedule_events", verbose_name=_("loan")
    )
    version = models.ForeignKey(
        LoanScheduleVersion,
        on_delete=models.PROTECT,
        related_name="events",
        verbose_name=_("schedule version"),
    )
    kind = models.CharField(_("kind"), max_length=20, choices=ScheduleEventKind.choices)
    date = models.DateField(_("date"))
    from_n = models.PositiveSmallIntegerField(_("from payment"))
    amount = models.DecimalField(
        _("amount"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, null=True, blank=True
    )
    recurring = models.BooleanField(_("recurring"), default=False)
    until = models.DateField(_("until"), null=True, blank=True)
    payments = models.PositiveSmallIntegerField(_("payments"), null=True, blank=True)
    new_rate = models.DecimalField(
        _("new annual rate (%)"),
        max_digits=RATE_DIGITS,
        decimal_places=RATE_PLACES,
        null=True,
        blank=True,
    )
    payment_type = models.CharField(
        _("payment type"), max_length=20, choices=PaymentType.choices, blank=True
    )
    payment_amount = models.DecimalField(
        _("payment"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, null=True, blank=True
    )
    rate_change = models.ForeignKey(
        LoanRateChange,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("rate change"),
    )
    reason = models.CharField(_("reason"), max_length=500)

    class Meta:
        ordering = ("loan", "date", "pk")
        verbose_name = _("loan schedule event")
        verbose_name_plural = _("loan schedule events")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(kind__in=ScheduleEventKind.values),
                name="finance_schedule_event_kind_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(from_n__gte=1), name="finance_schedule_event_from_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(amount__isnull=True) | models.Q(amount__gt=0),
                name="finance_schedule_event_amount_positive",
            ),
            models.CheckConstraint(
                condition=~models.Q(reason=""), name="finance_schedule_event_reason"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("loan", "date"), name="finance_sched_event_loan_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} · {self.date.isoformat()} (from payment {self.from_n})"


# ---- automatic loan posting (FN-03) ---------------------------------------------------------


class PostingKind(models.TextChoices):
    PAYMENT = "payment", _("Payment")
    ACCRUAL = "accrual", _("Interest accrual")
    STATEMENT_INTEREST = "statement_interest", _("Statement interest")


class PostingStatus(models.TextChoices):
    """``posted`` — the journal is in the books; ``held`` — it couldn't post on its date (a lock
    date or a closed period, FN-03-T04) and waits, never moved to another date; ``overdue`` — a
    payment not posted N days after its date (FN-03-T09)."""

    POSTED = "posted", _("Posted")
    HELD = "held", _("Held")
    OVERDUE = "overdue", _("Overdue")


class PostingSource(models.TextChoices):
    SCHEDULER = "scheduler", _("Daily job")
    MANUAL = "manual", _("Posted by a person")
    BANK_MATCH = "bank_match", _("Bank match")
    STATEMENT = "statement", _("Lender statement")


class LoanPosting(AuditedModel, OrgOwnedModel):
    """One automatic posting of a loan (FN-03, ADR-0010 §6) and its state.

    - ``kind`` payment — a schedule line posted (``n``, the ``version`` it was posted from):
      Dr the loan account (principal + extra) + Dr interest (interest) [+ Dr fee] [+ Dr variance]
      · Cr bank (what left the bank) for a borrowed loan, the mirror for a lent one; accrual —
      month-end accrued interest (``period_end``), reversed on ``reverse_on``; statement interest —
      a line of credit's interest from the bank statement (``calculated_interest`` beside it);
    - ``idempotency_key`` — unique per organisation: ``loan:<loan>:v<version>:n<n>`` for a payment
      (``payment_key``), ``loan:<loan>:accrual:<period end>`` … A second attempt finds the row and
      posts nothing; besides, one payment row per loan and payment number
      (``finance_posting_one_per_payment``) whatever the version, so the daily job, a bank match
      and "post now" can never post the same payment twice;
    - ``status`` posted (``entry`` set), held (``hold_code`` / ``hold_message``: the lock's own
      message) or overdue; ``source`` who posted it (daily job, a person, a bank match, a
      statement);
    - ``statement_line`` / ``bank_transaction`` — the bank line it was matched to (FN-03-T08).
    """

    loan = models.ForeignKey(
        Loan, on_delete=models.PROTECT, related_name="postings", verbose_name=_("loan")
    )
    kind = models.CharField(_("kind"), max_length=20, choices=PostingKind.choices)
    status = models.CharField(_("status"), max_length=10, choices=PostingStatus.choices)
    source = models.CharField(
        _("posted by"),
        max_length=12,
        choices=PostingSource.choices,
        default=PostingSource.MANUAL,
    )
    idempotency_key = models.CharField(_("idempotency key"), max_length=160)
    version = models.ForeignKey(
        LoanScheduleVersion,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="postings",
        verbose_name=_("schedule version"),
    )
    n = models.PositiveSmallIntegerField(_("payment number"), null=True, blank=True)
    date = models.DateField(_("date"))
    payment = models.DecimalField(
        _("amount"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, default=ZERO
    )
    principal = models.DecimalField(
        _("principal"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, default=ZERO
    )
    interest = models.DecimalField(
        _("interest"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, default=ZERO
    )
    extra = models.DecimalField(
        _("extra principal"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, default=ZERO
    )
    fee = models.DecimalField(
        _("fee"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, default=ZERO
    )
    variance = models.DecimalField(
        _("variance"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, default=ZERO
    )
    variance_account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("variance account"),
    )
    entry = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("journal entry"),
    )
    hold_code = models.CharField(_("reason code"), max_length=60, blank=True)
    hold_message = models.CharField(_("reason"), max_length=500, blank=True)
    notified_at = models.DateTimeField(_("notified at"), null=True, blank=True)
    #: Accruals (FN-03-T06): the period end the interest is accrued to and the reversal date.
    period_end = models.DateField(_("period end"), null=True, blank=True)
    reverse_on = models.DateField(_("reversed on"), null=True, blank=True)
    #: Line-of-credit statement interest (FN-03-T10): the interest Numo9 calculated for the
    #: statement period (the posted amount is the statement's) and the period's first day.
    calculated_interest = models.DecimalField(
        _("calculated interest"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        null=True,
        blank=True,
    )
    period_start = models.DateField(_("period start"), null=True, blank=True)
    statement_line = models.ForeignKey(
        "banking.StatementLine",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("statement line"),
    )
    bank_transaction = models.ForeignKey(
        "banking.BankTransaction",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("bank transaction"),
    )

    class Meta:
        ordering = ("loan", "-date", "-pk")
        verbose_name = _("loan posting")
        verbose_name_plural = _("loan postings")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "idempotency_key"), name="finance_posting_key_unique"
            ),
            models.UniqueConstraint(
                fields=("loan", "n"),
                condition=models.Q(kind="payment", deleted_at__isnull=True),
                name="finance_posting_one_per_payment",
            ),
            models.CheckConstraint(
                condition=models.Q(kind__in=PostingKind.values), name="finance_posting_kind_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=PostingStatus.values),
                name="finance_posting_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(source__in=PostingSource.values),
                name="finance_posting_source_valid",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(status=PostingStatus.POSTED, entry__isnull=False)
                    | (~models.Q(status=PostingStatus.POSTED) & models.Q(entry__isnull=True))
                ),
                name="finance_posting_entry_when_posted",
            ),
            models.CheckConstraint(
                condition=~models.Q(kind="payment") | models.Q(n__isnull=False),
                name="finance_posting_payment_has_n",
            ),
            models.CheckConstraint(
                condition=~models.Q(idempotency_key=""), name="finance_posting_key_required"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("loan", "kind", "status"), name="finance_posting_loan_idx"),
            models.Index(
                fields=("organisation", "status", "date"), name="finance_posting_status_idx"
            ),
        ]

    def __str__(self) -> str:
        label = f"#{self.n}" if self.n else self.get_kind_display()
        return f"{self.loan} · {label} · {self.date.isoformat()}"

    @property
    def is_posted(self) -> bool:
        return self.status == PostingStatus.POSTED


def payment_key(loan: Loan, version: int, n: int) -> str:
    """The idempotency key of payment ``n`` posted from schedule ``version`` of ``loan``."""
    return f"loan:{loan.public_id}:v{version}:n{n}"


class FinanceSettings(AuditedModel, OrgOwnedModel):
    """The organisation's Finance settings (FN-03-T06), one row per organisation, created with its
    defaults the first time they are read (``numo9.finance.accruals.finance_settings``).

    ``accrue_loan_interest`` — post the month-end accrual of loan interest (from the last payment
    date to the month end, reversed on the first day of the next month). On by default: Numo9's
    books are accrual-basis (the GST/HST cash basis of G-06 is a tax-reporting choice, not the
    books' basis).

    ``auto_interest_run`` (FN-04-T07) — charge late interest to customers automatically: on the
    1st of each month the interest run creates the interest invoices up to the month before's
    last day (``numo9.finance.interest_run``). Off by default: charging interest is the
    organisation's choice.

    The credit-terms accounts (FN-04-T11) — ``discount_received_account``,
    ``discount_allowed_account``, ``interest_income_account``, ``interest_expense_account``,
    ``penalty_account``: where the credit-terms postings go (``credit_accounts``); empty means
    the chart's default. Changes are audited like every settings change."""

    accrue_loan_interest = models.BooleanField(
        _("accrue loan interest at month end"), default=True, db_default=True
    )
    auto_interest_run = models.BooleanField(
        _("charge late interest automatically each month"), default=False, db_default=False
    )
    # FN-04-T11: where credit-terms postings go; empty = the chart's default account
    # (numo9.finance.credit_accounts). The discount accounts also route E-07's postings.
    discount_received_account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("discount received account"),
    )
    discount_allowed_account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("discount allowed account"),
    )
    interest_income_account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("interest income account"),
    )
    interest_expense_account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("interest expense account"),
    )
    penalty_account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("penalties account (not deductible)"),
    )

    class Meta:
        verbose_name = _("finance settings")
        verbose_name_plural = _("finance settings")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation",),
                condition=models.Q(deleted_at__isnull=True),
                name="finance_settings_one_per_org",
            ),
        ]

    def __str__(self) -> str:
        return str(_("Finance settings"))


# ---- lender statements (FN-03-T11, EXTRA X8) ------------------------------------------------


class StatementSource(models.TextChoices):
    CSV = "csv", _("CSV file")
    XLSX = "xlsx", _("Excel file")
    MANUAL = "manual", _("Typed in from a PDF or paper statement")


class LenderStatement(AuditedModel, OrgOwnedModel):
    """A statement the lender sent for a loan (FN-03-T11): its rows are compared with the schedule
    and the differences listed (``numo9.finance.lender_statements``). Nothing posts from it."""

    loan = models.ForeignKey(
        Loan, on_delete=models.PROTECT, related_name="lender_statements", verbose_name=_("loan")
    )
    source = models.CharField(_("source"), max_length=10, choices=StatementSource.choices)
    file_name = models.CharField(_("file name"), max_length=255, blank=True)
    statement_date = models.DateField(_("statement date"))
    reviewed_at = models.DateTimeField(_("reviewed at"), null=True, blank=True)
    reviewed_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("reviewed by"),
    )

    class Meta:
        ordering = ("loan", "-statement_date", "-pk")
        verbose_name = _("lender statement")
        verbose_name_plural = _("lender statements")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(source__in=StatementSource.values),
                name="finance_lender_statement_source_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.loan} · {self.statement_date.isoformat()}"


class LenderStatementLine(OrgOwnedModel):
    """One row of a lender statement: a payment date and whichever of payment, interest,
    principal and balance the lender shows (empty = not on the statement)."""

    statement = models.ForeignKey(
        LenderStatement,
        on_delete=models.CASCADE,
        related_name="lines",
        verbose_name=_("lender statement"),
    )
    row = models.PositiveIntegerField(_("row"))
    date = models.DateField(_("date"))
    payment = models.DecimalField(
        _("payment"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, null=True, blank=True
    )
    interest = models.DecimalField(
        _("interest"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, null=True, blank=True
    )
    principal = models.DecimalField(
        _("principal"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, null=True, blank=True
    )
    balance = models.DecimalField(
        _("balance"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, null=True, blank=True
    )

    class Meta:
        ordering = ("statement", "date", "row")
        verbose_name = _("lender statement line")
        verbose_name_plural = _("lender statement lines")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("statement", "row"), name="finance_lender_statement_row_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.date.isoformat()} {self.balance}"


# ---- supplier interest (FN-04-T08) ---------------------------------------------------------


class SupplierInterestSource(models.TextChoices):
    STATEMENT = "statement", _("A line of the supplier's statement")
    ACCRUAL = "accrual", _("Accrued per the supplier's terms")


class SupplierInterest(AuditedModel, OrgOwnedModel):
    """Late interest a supplier charges us (FN-04-T08), recorded as a bill — Dr interest expense
    (or the penalty account) / Cr AP — and kept here so it is never recorded twice
    (``numo9.finance.supplier_interest``):

    - from a **supplier statement** line (B-02, ``statement_line``, once per line), or
    - **accrued** per the supplier's terms on one overdue bill (``for_bill``) for the days
      ``start`` – ``end`` (the next accrual starts where this one ended);

    ``bill`` is the bill that posts it; ``non_deductible`` — a penalty, not deductible for
    income tax: it posts to the penalty account and feeds the K-07 tax-adjustment suggestion."""

    contact = models.ForeignKey(
        "contacts.Contact",
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=_("supplier"),
    )
    source = models.CharField(_("source"), max_length=10, choices=SupplierInterestSource.choices)
    date = models.DateField(_("date"))
    currency = models.CharField(_("currency"), max_length=3, default="CAD")
    amount = models.DecimalField(_("amount"), max_digits=18, decimal_places=2)
    non_deductible = models.BooleanField(
        _("penalty, not deductible"), default=False, db_default=False
    )
    bill = models.ForeignKey(
        "purchases.Bill",
        on_delete=models.PROTECT,
        related_name="supplier_interest",
        verbose_name=_("interest bill"),
    )
    statement_line = models.ForeignKey(
        "contacts.SupplierStatementLine",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("statement line"),
    )
    for_bill = models.ForeignKey(
        "purchases.Bill",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="interest_accrued",
        verbose_name=_("overdue bill"),
    )
    start = models.DateField(_("from"), null=True, blank=True)
    end = models.DateField(_("to"), null=True, blank=True)
    days = models.PositiveIntegerField(_("days"), null=True, blank=True)

    class Meta:
        ordering = ("date", "pk")
        verbose_name = _("supplier interest")
        verbose_name_plural = _("supplier interest")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="finance_supplier_interest_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(source__in=SupplierInterestSource.values),
                name="finance_supplier_interest_source_valid",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        source=SupplierInterestSource.STATEMENT,
                        statement_line__isnull=False,
                        for_bill__isnull=True,
                    )
                    | models.Q(
                        source=SupplierInterestSource.ACCRUAL,
                        statement_line__isnull=True,
                        for_bill__isnull=False,
                        start__isnull=False,
                        end__gt=models.F("start"),
                    )
                ),
                name="finance_supplier_interest_source_fields",
            ),
            models.UniqueConstraint(
                fields=("statement_line",),
                condition=models.Q(statement_line__isnull=False),
                name="finance_supplier_interest_line_once",
            ),
            models.UniqueConstraint(
                fields=("for_bill", "end"),
                condition=models.Q(for_bill__isnull=False),
                name="finance_supplier_interest_accrual_once",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.contact} {self.date:%Y-%m-%d}: {self.amount}"
