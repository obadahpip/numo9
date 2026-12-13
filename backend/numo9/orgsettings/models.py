"""Organisation settings (A-05).

``OrganisationSettings`` (A-05-T01) is the one settings row of an organisation: who it is (legal
and display name, industry, business structure), where it is (a Canadian mailing address and an
optional separate physical address — Province and Postal code, never "State" and "ZIP", gap-39),
how to reach it (phone, email, website), its fiscal year end, its base currency (CAD by default;
changed only before the first posting — ``numo9.currencies.base``, R-01-T06), its time zone
and default time format, and the default payment terms of sales and purchases.

It is an organisation record (``OrgOwnedModel``: scoped to the active organisation, public UUID,
soft delete) with every change in the audit log (``AuditedModel``, A-04), so a change made by a
background job reads ``System: <job>`` (gap-44). There is exactly one row per organisation
(database constraint); ``numo9.orgsettings.service.get_settings()`` reads it, creating it from the
organisation on first use.

``display_name`` and ``time_zone`` are mirrored onto ``tenancy.Organisation`` (``name``,
``time_zone``) in the same transaction: the organisation directory, the org switcher, the audit log
and the job scheduler read the organisation, and the settings page is the one place to change them.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, ClassVar

from django.core.exceptions import ValidationError
from django.core.validators import MaxLengthValidator, MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.utils.translation import gettext_lazy as _

from numo9.accounts.models import TimeFormat
from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import DEFAULT_TIME_ZONE, OrgOwnedModel, validate_time_zone

from .validators import (
    PROGRAM_TYPES,
    display_registration_number,
    normalise_phone,
    normalise_postal_code,
    normalise_registration_number,
    validate_organisation_legal_name,
    validate_postal_code,
    validate_postal_code_province,
    validate_province,
)

#: Default base currency of a Numo9 organisation (locked after the first posting, R-01-T06).
BASE_CURRENCY = "CAD"
#: Default country of an address (ISO 3166-1 alpha-2).
CANADA = "CA"
#: Longest payment term, in days.
MAX_TERM_DAYS = 365


class BusinessStructure(models.TextChoices):
    SOLE_PROPRIETORSHIP = "sole_proprietorship", _("Sole proprietorship")
    PARTNERSHIP = "partnership", _("Partnership")
    CORPORATION = "corporation", _("Corporation")
    NON_PROFIT = "non_profit", _("Non-profit organisation")
    CHARITY = "charity", _("Registered charity")
    COOPERATIVE = "cooperative", _("Co-operative")
    TRUST = "trust", _("Trust")
    OTHER = "other", _("Other")


class TermsType(models.TextChoices):
    """How a default due date is worked out (Xero teardown §3.2: "n of the following month" …)."""

    DAYS_AFTER_DOCUMENT = "days_after_document", _("days after the document date")
    DAYS_AFTER_MONTH_END = "days_after_month_end", _("days after the end of the document month")
    DAY_OF_FOLLOWING_MONTH = "day_of_following_month", _("of the following month")
    DAY_OF_CURRENT_MONTH = "day_of_current_month", _("of the current month")


#: Terms that name a day of a month (1–31) rather than a number of days (0–365).
DAY_OF_MONTH_TERMS: frozenset[str] = frozenset(
    {TermsType.DAY_OF_FOLLOWING_MONTH, TermsType.DAY_OF_CURRENT_MONTH}
)

#: Last day of each month; 29 February means the last day of February (leap years or not).
MONTH_DAYS: dict[int, int] = {
    1: 31,
    2: 29,
    3: 31,
    4: 30,
    5: 31,
    6: 30,
    7: 31,
    8: 31,
    9: 30,
    10: 31,
    11: 30,
    12: 31,
}

#: Address parts, stored once per address kind as ``<kind>_<part>``.
ADDRESS_PARTS: tuple[str, ...] = (
    "attention",
    "line1",
    "line2",
    "city",
    "province",
    "postal_code",
    "country",
)
ADDRESS_KINDS: tuple[str, ...] = ("mailing", "physical")


def _in(field: str, choices: type[models.TextChoices]) -> models.Q:
    return models.Q(**{f"{field}__in": choices.values})


CASH_TYPES = ("chequing", "savings", "credit_card", "line_of_credit", "loan", "cash", "clearing")


def default_cash_definition() -> list[str]:
    return ["chequing", "savings", "cash"]


def validate_cash_definition(value: object) -> None:
    if (
        not isinstance(value, list)
        or not value
        or len(set(value)) != len(value)
        or any(item not in CASH_TYPES for item in value)
    ):
        raise ValidationError(
            _("Choose one or more bank account types, each once."),
            code="orgsettings.cash_definition.invalid",
        )


class OrganisationSettings(AuditedModel, OrgOwnedModel):
    # ---- who -----------------------------------------------------------------------------
    legal_name = models.CharField(
        _("legal name"),
        max_length=200,
        blank=True,
        validators=[validate_organisation_legal_name],
        help_text=_("As registered; printed on statements, invoices and tax forms."),
    )
    display_name = models.CharField(
        _("display name"), max_length=200, help_text=_("The name people see in Numo9.")
    )
    industry = models.CharField(_("industry"), max_length=100, blank=True)
    structure = models.CharField(
        _("business structure"),
        max_length=32,
        choices=BusinessStructure.choices,
        default=BusinessStructure.CORPORATION,
    )

    # ---- where: mailing_<part> and physical_<part> for each part of ADDRESS_PARTS ---------
    mailing_attention = models.CharField(_("attention"), max_length=100, blank=True)
    mailing_line1 = models.CharField(_("street address or PO box"), max_length=200, blank=True)
    mailing_line2 = models.CharField(_("address line 2"), max_length=200, blank=True)
    mailing_city = models.CharField(_("city"), max_length=100, blank=True)
    mailing_province = models.CharField(
        _("province or territory"),
        max_length=50,
        blank=True,
        help_text=_("Two-letter code (ON, QC…) for a Canadian address."),
    )
    mailing_postal_code = models.CharField(_("postal code"), max_length=16, blank=True)
    mailing_country = models.CharField(
        _("country"),
        max_length=2,
        default=CANADA,
        help_text=_("ISO 3166-1 two-letter code; CA for Canada."),
    )
    physical_same_as_mailing = models.BooleanField(
        _("physical address same as mailing address"), default=True
    )
    physical_attention = models.CharField(_("attention"), max_length=100, blank=True)
    physical_line1 = models.CharField(_("street address or PO box"), max_length=200, blank=True)
    physical_line2 = models.CharField(_("address line 2"), max_length=200, blank=True)
    physical_city = models.CharField(_("city"), max_length=100, blank=True)
    physical_province = models.CharField(
        _("province or territory"),
        max_length=50,
        blank=True,
        help_text=_("Two-letter code (ON, QC…) for a Canadian address."),
    )
    physical_postal_code = models.CharField(_("postal code"), max_length=16, blank=True)
    physical_country = models.CharField(
        _("country"),
        max_length=2,
        default=CANADA,
        help_text=_("ISO 3166-1 two-letter code; CA for Canada."),
    )

    # ---- contact -------------------------------------------------------------------------
    phone = models.CharField(_("telephone"), max_length=32, blank=True)
    email = models.EmailField(_("email address"), max_length=254, blank=True)
    website = models.URLField(_("website"), max_length=200, blank=True)

    # ---- accounting ----------------------------------------------------------------------
    fye_month = models.PositiveSmallIntegerField(
        _("fiscal year end month"),
        default=12,
        validators=[MinValueValidator(1), MaxValueValidator(12)],
    )
    fye_day = models.PositiveSmallIntegerField(
        _("fiscal year end day"),
        default=31,
        validators=[MinValueValidator(1), MaxValueValidator(31)],
    )
    base_currency = models.CharField(
        _("base currency"), max_length=3, default=BASE_CURRENCY, editable=False
    )
    time_zone = models.CharField(
        _("time zone"), max_length=64, default=DEFAULT_TIME_ZONE, validators=[validate_time_zone]
    )
    time_format = models.CharField(
        _("time format"),
        max_length=3,
        choices=TimeFormat.choices,
        default=TimeFormat.H12,
        help_text=_(
            "Times on the organisation's documents and emails; each person sees their own "
            "preference in the app."
        ),
    )

    # ---- journal rules (C-03-T05) -----------------------------------------------------------
    journal_expense_requires_attachment = models.BooleanField(
        _("expense journals need an attachment"),
        default=False,
        db_default=False,
        help_text=_(
            "A journal with a line on an expense account can be posted only with a supporting "
            "document attached."
        ),
    )
    journal_expense_requires_contact = models.BooleanField(
        _("expense journal lines need a contact"),
        default=False,
        db_default=False,
        help_text=_("Every line of a journal on an expense account must name a contact."),
    )
    # ---- bills (E-02) -------------------------------------------------------------------------
    bill_requires_supplier_invoice_no = models.BooleanField(
        _("bills need the supplier's invoice number"),
        default=True,
        db_default=True,
        help_text=_(
            "A bill can be approved only with the supplier's invoice number, which must not be "
            "on another bill from the same supplier."
        ),
    )
    # ---- services bought from the practice in the portal (P-03-T05) --------------------------
    service_purchase_bills = models.BooleanField(
        _("record a bill for services bought in the portal"),
        default=True,
        db_default=True,
        help_text=_(
            "When you buy a service from your accountant in the portal, a bill from them is "
            "recorded in your books and marked paid."
        ),
    )
    service_purchase_paid_from = models.ForeignKey(
        "banking.BankAccount",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("services bought in the portal are paid from"),
        help_text=_(
            "The bank or credit card account those bills are paid from. Empty: Stripe Clearing."
        ),
    )
    # ---- documents in foreign currency (R-02-T09) -----------------------------------------------
    documents_show_currency_code = models.BooleanField(
        _("always show the currency code on documents"),
        default=False,
        db_default=False,
        help_text=_(
            "Amounts on invoices, credit notes and quotes print with their currency code "
            "(“CAD 1,000.00”), not only those in another currency (“USD 1,000.00”)."
        ),
    )
    # ---- reports (K-02-T09) -----------------------------------------------------------------
    cash_definition = models.JSONField(
        _("cash for the cash flow statement"),
        default=default_cash_definition,
        validators=[validate_cash_definition],
        help_text=_(
            "The bank account types the cash flow statement counts as cash: chequing, savings "
            "and cash by default; credit cards, lines of credit, loans and clearing accounts only "
            "when chosen."
        ),
    )
    # ---- journal approval (C-04-T01) --------------------------------------------------------
    journal_approval_threshold = models.DecimalField(
        _("journals need approval from"),
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text=_(
            "Manual journals of this total or more must be approved by someone other than their "
            "author before they post. Empty: journals never need approval (people's own approval "
            "limits still apply)."
        ),
    )
    # ---- invoice approval (D-03a-T05) --------------------------------------------------------
    invoice_approval_threshold = models.DecimalField(
        _("invoices need approval from"),
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text=_(
            "Invoices of this total or more wait for approval by someone other than the person "
            "who submitted them (D-03a-T05). Empty: no threshold (approval limits for invoices "
            "still route larger invoices to an approver)."
        ),
    )

    # ---- expense claims (E-04-T05) -----------------------------------------------------------
    expense_receipt_required_above = models.DecimalField(
        _("receipt required above (CAD)"),
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text=_(
            "An expense claim line above this amount can't be submitted without its receipt "
            "attached (E-04-T05). Empty: a receipt is never required."
        ),
    )

    # ---- goods receipts (E-01-T04) -----------------------------------------------------------
    po_receipt_tolerance_percent = models.DecimalField(
        _("over-receipt tolerance (%)"),
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text=_(
            "How much more than ordered may be received on a purchase order line without a "
            "warning, as a percentage of the ordered quantity (E-01-T04)."
        ),
    )
    po_over_receipt = models.CharField(
        _("receiving more than the tolerance"),
        max_length=8,
        choices=[("warn", _("Warn")), ("block", _("Block"))],
        default="warn",
        help_text=_("Warn: allowed once confirmed. Block: refused (E-01-T04)."),
    )
    # ---- 3-way match (E-01-T07) --------------------------------------------------------------
    po_match_quantity_tolerance_percent = models.DecimalField(
        _("match: quantity tolerance (%)"),
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text=_(
            "How much more than ordered or received may be billed on a purchase order line and "
            "still be within tolerance (amber), as a percentage (E-01-T07). Empty: the "
            "over-receipt tolerance."
        ),
    )
    po_match_price_tolerance_percent = models.DecimalField(
        _("match: price tolerance (%)"),
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text=_(
            "How far a bill's unit price may be from the purchase order's and still be within "
            "tolerance (amber), as a percentage (E-01-T07). Empty: the over-receipt tolerance."
        ),
    )
    # ---- inventory (H-03-T04) -----------------------------------------------------------------
    inventory_allow_backorder = models.BooleanField(
        _("allow back-orders by default"),
        default=False,
        db_default=False,
        help_text=_(
            "Whether a tracked item may be issued beyond what is on hand (stock goes below zero "
            "until it is received) when the item has no setting of its own (H-03-T04)."
        ),
    )

    # ---- cheques (E-06-T09) ------------------------------------------------------------------
    cheque_stale_days = models.PositiveSmallIntegerField(
        _("cheques: stale-dated after (days)"),
        default=180,
        db_default=180,
        validators=[MinValueValidator(1), MaxValueValidator(3650)],
        help_text=_(
            "An issued or printed cheque still not cleared this many days after its date becomes "
            "Stale-dated (the daily job, E-06-T09). Canadian banks may refuse a cheque older "
            "than six months: 180 days by default."
        ),
    )

    # ---- default payment terms -------------------------------------------------------------
    sales_terms_type = models.CharField(
        _("sales: default due date"),
        max_length=32,
        choices=TermsType.choices,
        default=TermsType.DAYS_AFTER_DOCUMENT,
    )
    sales_terms_days = models.PositiveSmallIntegerField(
        _("sales: days or day"), default=30, validators=[MaxValueValidator(MAX_TERM_DAYS)]
    )
    purchase_terms_type = models.CharField(
        _("purchases: default due date"),
        max_length=32,
        choices=TermsType.choices,
        default=TermsType.DAYS_AFTER_DOCUMENT,
    )
    purchase_terms_days = models.PositiveSmallIntegerField(
        _("purchases: days or day"), default=30, validators=[MaxValueValidator(MAX_TERM_DAYS)]
    )

    class Meta:
        verbose_name = _("organisation settings")
        verbose_name_plural = _("organisation settings")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=["organisation"], name="orgsettings_one_per_org"),
            # CAD by default; another ISO code only before the first posting (R-01-T06).
            models.CheckConstraint(
                condition=models.Q(base_currency__regex=r"^[A-Z]{3}$"),
                name="orgsettings_base_currency_iso",
            ),
            models.CheckConstraint(
                condition=models.Q(fye_month__gte=1, fye_month__lte=12),
                name="orgsettings_fye_month_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(fye_day__gte=1, fye_day__lte=31),
                name="orgsettings_fye_day_valid",
            ),
            models.CheckConstraint(
                condition=_in("structure", BusinessStructure), name="orgsettings_structure_valid"
            ),
            models.CheckConstraint(
                condition=_in("time_format", TimeFormat), name="orgsettings_time_format_valid"
            ),
            models.CheckConstraint(
                condition=_in("sales_terms_type", TermsType)
                & _in("purchase_terms_type", TermsType),
                name="orgsettings_terms_type_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(sales_terms_days__lte=MAX_TERM_DAYS)
                & models.Q(purchase_terms_days__lte=MAX_TERM_DAYS),
                name="orgsettings_terms_days_valid",
            ),
        ]

    def __str__(self) -> str:
        return self.display_name

    def audit_label(self) -> str:
        return self.display_name or self.legal_name

    # ---- derived -------------------------------------------------------------------------

    @property
    def printed_name(self) -> str:
        """The name on statements and tax forms: the legal name, else the display name."""
        return self.legal_name or self.display_name

    def address(self, kind: str) -> dict[str, str]:
        """One address as ``{part: value}``; the physical one follows the mailing one when
        ``physical_same_as_mailing``."""
        if kind not in ADDRESS_KINDS:
            raise ValueError(f"Unknown address kind {kind!r}.")
        source = "mailing" if kind == "physical" and self.physical_same_as_mailing else kind
        return {part: str(getattr(self, f"{source}_{part}")) for part in ADDRESS_PARTS}

    # ---- validation and save -------------------------------------------------------------

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}
        if self.fye_month in MONTH_DAYS and not 1 <= self.fye_day <= MONTH_DAYS[self.fye_month]:
            errors.setdefault("fye_day", []).append(
                ValidationError(
                    _("That month has no day %(day)d."),
                    code="orgsettings.fye_day_invalid",
                    params={"day": self.fye_day},
                )
            )
        for prefix in ("sales", "purchase"):
            kind = getattr(self, f"{prefix}_terms_type")
            days = getattr(self, f"{prefix}_terms_days")
            if kind in DAY_OF_MONTH_TERMS and not 1 <= days <= 31:
                errors.setdefault(f"{prefix}_terms_days", []).append(
                    ValidationError(
                        _("Choose a day of the month from 1 to 31."),
                        code="orgsettings.terms_day_invalid",
                    )
                )
        for kind in ADDRESS_KINDS:
            if kind == "physical" and self.physical_same_as_mailing:
                continue
            self._clean_address(kind, errors)
        if self.phone:
            try:
                self.phone = normalise_phone(self.phone)
            except ValidationError as error:
                errors.setdefault("phone", []).append(error)
        self._clean_base_currency(errors)
        if errors:
            raise ValidationError(errors)

    def _clean_base_currency(self, errors: dict[str, list[ValidationError]]) -> None:
        """An ISO code; changed only before the first posting (R-01-T06, numo9.currencies.base)."""
        from numo9.contacts.validators import validate_currency
        from numo9.currencies.base import check_base_change

        try:
            validate_currency(self.base_currency)
        except ValidationError as error:
            errors.setdefault("base_currency", []).append(error)
            return
        if not self.pk:
            return
        stored = (
            type(self)
            ._base_manager.filter(pk=self.pk)
            .values_list("base_currency", flat=True)
            .first()
        )
        if stored and stored != self.base_currency:
            try:
                check_base_change(self.organisation, stored, self.base_currency)
            except ValidationError as error:
                errors.setdefault("base_currency", []).extend(error.error_dict["base_currency"])

    def _clean_address(self, kind: str, errors: dict[str, list[ValidationError]]) -> None:
        """Canadian addresses: a known province, a ``A1A 1A1`` postal code in that province."""
        country = getattr(self, f"{kind}_country")
        if not re.fullmatch(r"[A-Z]{2}", country):
            errors.setdefault(f"{kind}_country", []).append(
                ValidationError(
                    _("Use the two-letter country code, e.g. CA."),
                    code="orgsettings.country.invalid",
                )
            )
            return
        if country != CANADA:
            return
        province = getattr(self, f"{kind}_province")
        postal_code = getattr(self, f"{kind}_postal_code")
        checks = (
            (f"{kind}_province", validate_province, (province,)),
            (f"{kind}_postal_code", validate_postal_code, (postal_code,)),
        )
        failed = False
        for field, check, args in checks:
            try:
                check(*args)
            except ValidationError as error:
                errors.setdefault(field, []).append(error)
                failed = True
        if not failed:
            try:
                validate_postal_code_province(postal_code, province)
            except ValidationError as error:
                errors.setdefault(f"{kind}_postal_code", []).append(error)

    def normalise(self) -> None:
        """Tidy user input before validation (surrounding spaces, the currency code)."""
        for name in ("legal_name", "display_name", "industry", "email", "website", "phone"):
            setattr(self, name, (getattr(self, name) or "").strip())
        for kind in ADDRESS_KINDS:
            for part in ADDRESS_PARTS:
                name = f"{kind}_{part}"
                setattr(self, name, (getattr(self, name) or "").strip())
            country = getattr(self, f"{kind}_country").upper() or CANADA
            setattr(self, f"{kind}_country", country)
            if country == CANADA:
                province = getattr(self, f"{kind}_province").upper()
                setattr(self, f"{kind}_province", province)
                postal = normalise_postal_code(getattr(self, f"{kind}_postal_code"))
                setattr(self, f"{kind}_postal_code", postal)
        self.base_currency = (self.base_currency or BASE_CURRENCY).strip().upper()

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.normalise()
        self.validate(update_fields=kwargs.get("update_fields"))
        with transaction.atomic():
            super().save(*args, **kwargs)
            self._mirror_to_organisation()

    def validate(self, update_fields: Any = None) -> None:
        """Field and cross-field rules; every problem is reported at once (one form, one pass)."""
        errors: dict[str, Any] = {}
        try:
            self.clean_fields(exclude=self._clean_exclude(update_fields))
        except ValidationError as error:
            errors = error.update_error_dict(errors)
        try:
            self.clean()
        except ValidationError as error:
            errors = error.update_error_dict(errors)
        if errors:
            raise ValidationError(errors)

    def _clean_exclude(self, update_fields: Any) -> list[str]:
        # Relations and bookkeeping are set by the platform, not validated as user input.
        exclude = ["organisation", "created_by", "public_id"]
        if update_fields is not None:
            names = {self._meta.get_field(n).name for n in update_fields}
            exclude += [f.name for f in self._meta.concrete_fields if f.name not in names]
        return exclude

    def _mirror_to_organisation(self) -> None:
        organisation = self.organisation
        changed = []
        if self.display_name and organisation.name != self.display_name:
            organisation.name = self.display_name
            changed.append("name")
        if organisation.time_zone != self.time_zone:
            organisation.time_zone = self.time_zone
            changed.append("time_zone")
        if changed:
            organisation.save(update_fields=[*changed, "updated_at"])


# ---- tax registrations (A-05-T03) ------------------------------------------------------------


class RegistrationType(models.TextChoices):
    """The statutory numbers on the one Tax Registrations page (gap-39)."""

    BN = "bn", _("Business Number (BN)")
    RT = "rt", _("GST/HST program account (RT)")
    RP = "rp", _("Payroll program account (RP)")
    RC = "rc", _("Corporate income tax program account (RC)")
    QST = "qst", _("Quebec QST number")
    PST_BC = "pst_bc", _("British Columbia PST number")
    PST_SK = "pst_sk", _("Saskatchewan PST number")
    RST_MB = "rst_mb", _("Manitoba RST number")


class RegistrationStatus(models.TextChoices):
    PENDING = "pending", _("Applied for")
    ACTIVE = "active", _("Registered")
    CLOSED = "closed", _("Closed")


def _periods_overlap(a: TaxRegistration, b: TaxRegistration) -> bool:
    """Effective periods overlap (an empty start or end is open-ended)."""
    a_starts_before_b_ends = (
        b.effective_to is None or a.effective_from is None or (a.effective_from <= b.effective_to)
    )
    b_starts_before_a_ends = (
        a.effective_to is None or b.effective_from is None or (b.effective_from <= a.effective_to)
    )
    return a_starts_before_b_ends and b_starts_before_a_ends


#: Registrations with reporting periods and returns (G-03a): GST/HST and Quebec QST.
FILING_TYPES: frozenset[str] = frozenset({RegistrationType.RT, RegistrationType.QST})


class TaxRegistration(AuditedModel, OrgOwnedModel):
    """One statutory registration of the organisation (A-05-T03): its Business Number, a CRA
    program account (RT GST/HST, RP payroll, RC corporate income tax), its Quebec QST number or a
    provincial sales tax number (BC PST, Saskatchewan PST, Manitoba RST).

    ``number`` is stored in a canonical form (``123456782RT0001``) and checked for its type —
    [EXTRA] including the Business Number's check digit, on its own and inside every program
    account; a program account must carry the organisation's BN when one is registered for the
    same dates (and a BN must match the program accounts already there). Periods of the same
    registration (the BN, or the same number) may not overlap. Every change — a
    status change above all — is in the audit log with its author (gap-44).
    """

    type = models.CharField(_("type"), max_length=16, choices=RegistrationType.choices)
    number = models.CharField(_("number"), max_length=20)
    effective_from = models.DateField(_("effective from"), null=True, blank=True)
    effective_to = models.DateField(_("effective to"), null=True, blank=True)
    status = models.CharField(
        _("status"),
        max_length=16,
        choices=RegistrationStatus.choices,
        default=RegistrationStatus.ACTIVE,
    )
    cra_approval_ref = models.CharField(
        _("CRA approval reference"),
        max_length=100,
        blank=True,
        help_text=_("Reference of the CRA or Revenu Québec letter approving the registration."),
    )

    class Meta:
        ordering = ("type", "number", "effective_from")
        verbose_name = _("tax registration")
        verbose_name_plural = _("tax registrations")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=_in("type", RegistrationType), name="orgsettings_registration_type_valid"
            ),
            models.CheckConstraint(
                condition=_in("status", RegistrationStatus),
                name="orgsettings_registration_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(effective_from__isnull=True)
                | models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=models.F("effective_from")),
                name="orgsettings_registration_period_valid",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "type"), name="orgsettings_reg_type_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.get_type_display()} {self.display_number}"

    def audit_label(self) -> str:
        return str(self)

    @property
    def display_number(self) -> str:
        return display_registration_number(self.type, self.number)

    # ---- filing (G-03a-T03): the GST/HST (RT) and QST registrations file returns ----------

    @property
    def files_returns(self) -> bool:
        return self.type in FILING_TYPES

    @property
    def start_date(self) -> Any:
        """The day periods start (the registration's effective date)."""
        return self.effective_from

    @property
    def stop_date(self) -> Any:
        """The last day of periods (None: open-ended)."""
        return self.effective_to

    @property
    def business_number(self) -> str:
        """The BN the registration belongs to (empty for QST and provincial numbers)."""
        if self.type == RegistrationType.BN or self.type in PROGRAM_TYPES:
            return self.number[:9]
        return ""

    # ---- validation and save -------------------------------------------------------------

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}
        if self.type in RegistrationType.values:
            try:
                self.number = normalise_registration_number(self.type, self.number)
            except ValidationError as error:
                errors.setdefault("number", []).append(error)
        if self.effective_from and self.effective_to and self.effective_to < self.effective_from:
            errors.setdefault("effective_to", []).append(
                ValidationError(
                    _("The end date is before the start date."),
                    code="orgsettings.registration.period_invalid",
                )
            )
        if not errors:
            self._check_against_others(errors)
        if errors:
            raise ValidationError(errors)

    def _others(self) -> models.QuerySet[TaxRegistration]:
        return (
            TaxRegistration._base_manager.filter(
                organisation_id=self.organisation_id, deleted_at__isnull=True
            )
            .exclude(pk=self.pk)
            .order_by("effective_from")
        )

    def _check_against_others(self, errors: dict[str, list[ValidationError]]) -> None:
        others = list(self._others())
        if self.deleted_at is None:
            same = [
                other
                for other in others
                if other.type == self.type
                and (self.type == RegistrationType.BN or other.number == self.number)
                and _periods_overlap(self, other)
            ]
            if same:
                errors.setdefault("effective_from", []).append(
                    ValidationError(
                        _(
                            "%(registration)s is already registered for these dates: end it "
                            "before adding another."
                        ),
                        code="orgsettings.registration.overlap",
                        params={"registration": str(same[0])},
                    )
                )
        if self.type == RegistrationType.BN:
            foreign = [
                o
                for o in others
                if o.type in PROGRAM_TYPES
                and o.business_number != self.number
                and _periods_overlap(self, o)
            ]
            if foreign:
                errors.setdefault("number", []).append(
                    ValidationError(
                        _(
                            "%(registration)s carries Business Number %(bn)s: the organisation's "
                            "BN and its program accounts must match."
                        ),
                        code="orgsettings.registration.bn_mismatch",
                        params={"registration": str(foreign[0]), "bn": foreign[0].business_number},
                    )
                )
        if self.type in PROGRAM_TYPES:
            bns = {
                o.number
                for o in others
                if o.type == RegistrationType.BN and _periods_overlap(self, o)
            }
            if bns and self.business_number not in bns:
                errors.setdefault("number", []).append(
                    ValidationError(
                        _(
                            "This program account belongs to BN %(bn)s, not to the "
                            "organisation's Business Number %(registered)s."
                        ),
                        code="orgsettings.registration.bn_mismatch",
                        params={"bn": self.business_number, "registered": ", ".join(sorted(bns))},
                    )
                )

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.cra_approval_ref = (self.cra_approval_ref or "").strip()
        errors: dict[str, Any] = {}
        try:
            self.clean_fields(exclude=["organisation", "created_by", "public_id"])
        except ValidationError as error:
            errors = error.update_error_dict(errors)
        if not errors:
            try:
                self.clean()
            except ValidationError as error:
                errors = error.update_error_dict(errors)
        if errors:
            raise ValidationError(errors)
        super().save(*args, **kwargs)


# ---- lock dates (A-05-T04) -------------------------------------------------------------------


class LockModule(models.TextChoices):
    """The modules a lock date applies to: "AP locked, GL open" is possible (gap-44)."""

    GL = "gl", _("General ledger")
    AR = "ar", _("Sales and accounts receivable")
    AP = "ap", _("Purchases and accounts payable")
    BANK = "bank", _("Bank")
    PAYROLL = "payroll", _("Payroll")
    TAX = "tax", _("Sales tax")


class LockLevel(models.TextChoices):
    """Who the lock stops. Advisers are the accountant practice roles (A-03)."""

    ADVISERS_ONLY = "advisers_only", _("Everyone except advisers")
    EVERYONE = "everyone", _("Everyone")


REASON_MAX = 500


class LockDate(AuditedModel, OrgOwnedModel):
    """A lock date of one module at one level (A-05-T04): changes dated on or before ``date`` are
    refused for the people the level stops (the lock service, A-05-T05).

    - ``advisers_only`` stops everyone except advisers (accountants of an assigned practice);
      ``everyone`` stops advisers too. The ``everyone`` date is never later than the
      ``advisers_only`` date of the same module (advisers are never locked out of more than
      everyone else).
    - ``date`` empty: the module is not locked at that level.
    - ``reason`` — why the lock was set or moved: required when the lock moves **backwards**
      (an earlier date, or removed), because that reopens closed periods. Use ``set_lock()``,
      which takes the date and the reason of the change together.
    - **History via audit**: every change is an ``orgsettings.lockdate.*`` event with the old and
      new date and reason and its author (the record history drawer shows it, A-04-T10).

    One row per organisation, module and level (database constraint).
    """

    module = models.CharField(_("module"), max_length=16, choices=LockModule.choices)
    level = models.CharField(_("level"), max_length=16, choices=LockLevel.choices)
    date = models.DateField(
        _("lock date"),
        null=True,
        blank=True,
        help_text=_("Changes dated on or before this date are refused."),
    )
    reason = models.TextField(
        _("reason"), max_length=REASON_MAX, blank=True, validators=[MaxLengthValidator(REASON_MAX)]
    )

    class Meta:
        ordering = ("module", "level")
        verbose_name = _("lock date")
        verbose_name_plural = _("lock dates")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "module", "level"),
                condition=models.Q(deleted_at__isnull=True),
                name="orgsettings_lock_one_per_module_level",
            ),
            models.CheckConstraint(
                condition=_in("module", LockModule), name="orgsettings_lock_module_valid"
            ),
            models.CheckConstraint(
                condition=_in("level", LockLevel), name="orgsettings_lock_level_valid"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_module_display()} — {self.get_level_display()}"

    def audit_label(self) -> str:
        return str(self)

    def set_lock(self, date: Any, reason: str = "") -> None:
        """Set the date and the reason of this change (validated on save)."""
        self.date = date
        self.reason = reason

    def _stored(self) -> LockDate | None:
        if self._state.adding or self.pk is None:
            return None
        return LockDate._base_manager.filter(pk=self.pk).first()

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}
        self.reason = (self.reason or "").strip()
        stored = self._stored()
        if stored is not None and (stored.module, stored.level) != (self.module, self.level):
            errors.setdefault("module", []).append(
                ValidationError(
                    _("A lock date's module and level don't change: set another lock instead."),
                    code="orgsettings.lock.immutable",
                )
            )
        previous = stored.date if stored is not None else None
        moved_back = previous is not None and (self.date is None or self.date < previous)
        if moved_back and not self.reason:
            errors.setdefault("reason", []).append(
                ValidationError(
                    _(
                        "Moving a lock date back reopens %(date)s and earlier: say why in the "
                        "reason."
                    ),
                    code="orgsettings.lock.reason_required",
                    params={"date": previous.isoformat() if previous else ""},
                )
            )
        if self.date is not None and not errors:
            self._check_levels(errors)
        if errors:
            raise ValidationError(errors)

    def _check_levels(self, errors: dict[str, list[ValidationError]]) -> None:
        """The everyone lock is never later than the advisers-only lock of the module."""
        other_level = (
            LockLevel.ADVISERS_ONLY if self.level == LockLevel.EVERYONE else LockLevel.EVERYONE
        )
        other = (
            LockDate._base_manager.filter(
                organisation_id=self.organisation_id,
                module=self.module,
                level=other_level,
                deleted_at__isnull=True,
                date__isnull=False,
            )
            .exclude(pk=self.pk)
            .first()
        )
        if other is None or other.date is None or self.date is None:
            return
        everyone, advisers = (
            (self.date, other.date) if self.level == LockLevel.EVERYONE else (other.date, self.date)
        )
        if everyone > advisers:
            errors.setdefault("date", []).append(
                ValidationError(
                    _(
                        "The lock for everyone (%(everyone)s) can't be later than the lock for "
                        "everyone except advisers (%(advisers)s)."
                    ),
                    code="orgsettings.lock.levels_out_of_order",
                    params={"everyone": everyone.isoformat(), "advisers": advisers.isoformat()},
                )
            )

    def save(self, *args: Any, **kwargs: Any) -> None:
        errors: dict[str, Any] = {}
        try:
            self.clean_fields(exclude=["organisation", "created_by", "public_id"])
        except ValidationError as error:
            errors = error.update_error_dict(errors)
        if not errors:
            try:
                self.clean()
            except ValidationError as error:
                errors = error.update_error_dict(errors)
        if errors:
            raise ValidationError(errors)
        super().save(*args, **kwargs)


# ---- numbering (A-05-T08) --------------------------------------------------------------------


class DocType(models.TextChoices):
    """Documents numbered by the organisation's sequences (D-02 quotes, D-03 invoices, D-04
    credit notes, E-01 purchase orders, E-02 bills) and contacts (B-01-T02: the contact number).
    Journals have their own gap-free sequence (C-02) and cheques one per bank account (E-06)."""

    INVOICE = "invoice", _("Invoice")
    CREDIT_NOTE = "credit_note", _("Credit note")
    QUOTE = "quote", _("Quote")
    PURCHASE_ORDER = "purchase_order", _("Purchase order")
    BILL = "bill", _("Bill")
    CONTACT = "contact", _("Contact")
    EXPENSE_CLAIM = "expense_claim", _("Expense claim")


#: The pattern each sequence starts with: ``INV-0001``, ``CN-0001``, ``QU-0001``, ``PO-0001``,
#: ``C-0001`` (contacts).
DEFAULT_PREFIXES: dict[str, str] = {
    DocType.INVOICE: "INV-",
    DocType.CREDIT_NOTE: "CN-",
    DocType.QUOTE: "QU-",
    DocType.PURCHASE_ORDER: "PO-",
    DocType.BILL: "BILL-",
    DocType.CONTACT: "C-",
    DocType.EXPENSE_CLAIM: "EXP-",
}
DEFAULT_PADDING = 4
MAX_PADDING = 10
PREFIX_MAX = 10
#: Letters, digits and the separators people use in document numbers (INV-, 2026/, #).
PREFIX = re.compile(r"^[A-Za-z0-9#/_.\-]*$")


class NumberingSequence(AuditedModel, OrgOwnedModel):
    """The next number of one document type (A-05-T08): ``prefix`` + ``next_number`` padded with
    zeros to ``padding`` digits — ``INV-0042``; a number longer than the padding just grows
    (``INV-10000``). ``prefix=""`` and ``padding=1`` give plain numbers (``101``).

    Numbers are handed out by ``numo9.orgsettings.numbering.allocate_number()`` under a row lock
    (``SELECT … FOR UPDATE``) inside the caller's transaction, so concurrent documents never get
    the same number and a rolled-back document gives its number back (no gap). Allocation is not an
    audit event (the document's own creation is); a person changing the prefix, padding or next
    number is.
    """

    doc_type = models.CharField(_("document type"), max_length=32, choices=DocType.choices)
    prefix = models.CharField(_("prefix"), max_length=PREFIX_MAX, blank=True)
    next_number = models.PositiveBigIntegerField(
        _("next number"), default=1, validators=[MinValueValidator(1)]
    )
    padding = models.PositiveSmallIntegerField(
        _("digits"),
        default=DEFAULT_PADDING,
        validators=[MinValueValidator(1), MaxValueValidator(MAX_PADDING)],
        help_text=_("Minimum digits of the number, padded with zeros (4: 0001)."),
    )

    class Meta:
        ordering = ("doc_type",)
        verbose_name = _("numbering sequence")
        verbose_name_plural = _("numbering sequences")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "doc_type"),
                condition=models.Q(deleted_at__isnull=True),
                name="orgsettings_numbering_one_per_doc_type",
            ),
            models.CheckConstraint(
                condition=_in("doc_type", DocType), name="orgsettings_numbering_doc_type_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(next_number__gte=1), name="orgsettings_numbering_next_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(padding__gte=1, padding__lte=MAX_PADDING),
                name="orgsettings_numbering_padding_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_doc_type_display()} {self.preview}"

    def audit_label(self) -> str:
        return str(self.get_doc_type_display())

    def format(self, number: int) -> str:
        return f"{self.prefix}{number:0{self.padding}d}"

    @property
    def preview(self) -> str:
        """The number the next document will get."""
        return self.format(self.next_number)

    def clean(self) -> None:
        self.prefix = (self.prefix or "").strip()
        if not PREFIX.match(self.prefix):
            raise ValidationError(
                {
                    "prefix": ValidationError(
                        _("A prefix uses letters, digits and - / _ . # only (e.g. INV-)."),
                        code="orgsettings.numbering.prefix_invalid",
                    )
                }
            )

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.prefix = (self.prefix or "").strip()
        errors: dict[str, Any] = {}
        try:
            self.clean_fields(exclude=["organisation", "created_by", "public_id"])
        except ValidationError as error:
            errors = error.update_error_dict(errors)
        try:
            self.clean()
        except ValidationError as error:
            errors = error.update_error_dict(errors)
        if errors:
            raise ValidationError(errors)
        super().save(*args, **kwargs)
