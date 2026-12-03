"""Fixed assets & CCA (I-01): the data model of the asset register.

``CCAClass`` (I-01-T02) — a capital cost allowance class of Schedule II of the Income Tax
Regulations, as **platform data**: the same rows for every organisation (``tenancy.checks``
allow-list), effective-dated so a class whose rate, cost cap or availability changes is a new row,
never an edit of the old one. Seeded by ``seed_cca_classes`` (I-01-T03).

- ``class_no`` — the class number as the CRA writes it (``8``, ``10.1``, ``14.1``); with
  ``effective_from`` it is unique (one version of a class starts on a given day);
- ``description`` — what the class holds, in English (the picker's example text);
- ``rate`` — the CCA rate in percent (20.00 for Class 8). Required for declining-balance
  classes; empty for a straight-line class whose term comes from the asset (Class 13 —
  leasehold improvements over the lease);
- ``method`` — declining balance or straight-line (``DepreciationMethod``);
- ``half_year_rule`` — the class's default for the half-year rule (Reg. 1100(2)): on, except for
  classes flagged exempt; the asset may override it;
- ``aii_eligible`` — property of the class can get the Accelerated Investment Incentive;
- ``immediate_expensing_eligible`` — property of the class can be designated immediate expensing
  property (classes 1 to 6, 14.1, 17, 47, 49 and 51 are excluded);
- ``cost_cap`` — the prescribed cost limit before sales tax (Class 10.1 passenger vehicles,
  Class 54 zero-emission vehicles); empty when the class has none;
- ``effective_from`` / ``effective_to`` — first and **last** day of acquisition the row applies
  to (``effective_to`` empty = still in force). ``CCAClass.objects.on(day)`` and
  ``class_on(class_no, day)`` answer "which version applies on this day".

``AssetType`` (I-01-T04) — an organisation's kind of fixed asset (furniture and fixtures, computer
equipment, vehicles…), the link between the register and the chart of accounts. Each type maps to
exactly **one** account of each kind, checked against the account's chart type (gap #18):

- ``cost_account`` — where the cost sits: a Fixed asset (or Intangible asset) account, e.g.
  1620 Furniture and fixtures;
- ``accum_dep_account`` — the contra account the book amortization accumulates in: an
  Accumulated amortization account, e.g. 1621;
- ``dep_expense_account`` — the expense the book amortization posts to: an Expense account,
  e.g. 6500 Amortization of tangible assets;

all three of this organisation, not archived. Then the defaults a new asset of the type starts
with: ``default_book_method`` (straight-line or declining balance) with its
``default_book_rate`` (declining balance, percent) or ``default_useful_life_months``
(straight-line) — the same consistency rules as an asset's book (``check_book_settings``) — and
``default_cca_class_no``, the CCA class **number** (``8``): a number rather than a version, so the
asset picks the version in force on its in-service date (Class 10.1 limits change every year).
``name`` is unique in the organisation (case ignored, among live types). ``template_key`` names
the default type the chart template created (``furniture``…, I-01-T05), empty for the
organisation's own; it survives renaming.

``FixedAsset`` (I-01-T06) — one asset of the register (org-owned, audited, row-level security):

- identity — ``number`` (``FA-0001``: unique in the organisation with case ignored among live
  assets; given automatically when left empty), ``name``, ``asset_type`` (its accounts are the
  asset's accounts), ``serial_number``, ``location``;
- dates and amounts — ``purchase_date``, ``in_service_date`` (amortization and CCA start from
  it), ``cost`` (in CAD; the bill line's amount net of recoverable tax), ``residual_value``
  (book residual), ``opening_accum_dep`` (accumulated amortization brought in for an asset bought
  before the organisation's conversion date — C-05);
- accounting book — ``book_method`` (straight-line / declining balance), ``book_rate``
  (percent, declining balance), ``useful_life_months`` (straight-line), ``convention``
  (full month: a month counts from the in-service month; half month: an asset in service after
  the 15th starts the next month — ``Convention``);
- tax book — ``cca_class`` (the CCA class **version** in force on the in-service date),
  ``half_year_rule`` (starts from the class default), ``aii_flag`` (claim the Accelerated
  Investment Incentive), ``immediate_expensing`` (designated immediate expensing property);
- ``status`` — Draft → Registered → Disposed (``AssetStatus``); only a draft may be incomplete;
- ``source_bill_line`` — the bill line the asset came from (E-02), if any; ``SET_NULL`` so a
  draft bill's lines can be rewritten — the "deleted bill while the asset is registered" rule is
  enforced by the register action (I-01-T10/T11), not by the foreign key;
- ``source_entry`` + ``source_line_id`` — the journal line the cost was posted by when it came
  from a journal rather than a bill (I-01-T10; journal lines have a composite key, so the entry
  and the line's id); an asset has one source at most; ``registered_at`` / ``registered_by`` —
  when and by whom it was registered.

The registration rules (cost > 0, in-service not before purchase, method fields consistent…)
live in ``numo9.assets.validation`` (I-01-T07); ``clean()`` runs them.
"""

from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal
from typing import Any, ClassVar

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

#: A CCA class number: one or two digits, optionally a dot and one or two digits (``10.1``).
CCA_CLASS_NO_PATTERN = r"^[0-9]{1,2}(\.[0-9]{1,2})?$"
MONEY_DIGITS = 18
MONEY_PLACES = 2


class AssetsError(ValidationError):
    """A refused change to a fixed-asset record: ``{field: [error]}``, each error with a stable
    code (``assets.…``)."""

    @classmethod
    def on(cls, field: str, message: Any, code: str) -> AssetsError:
        return cls({field: ValidationError(message, code=code)})


class DepreciationMethod(models.TextChoices):
    """How an amount is written off: a fixed share of the remaining balance each year (declining
    balance) or an equal amount over a term (straight-line). Used by CCA classes (tax book) and
    by assets and asset types (accounting book)."""

    DECLINING_BALANCE = "db", _("Declining balance")
    STRAIGHT_LINE = "sl", _("Straight-line")


def cca_sort_key(class_no: str) -> int:
    """``8`` → 800, ``10.1`` → 1001, ``14.1`` → 1401: classes in the CRA's numeric order."""
    major, _dot, minor = (class_no or "0").partition(".")
    try:
        return int(major) * 100 + (int(minor) if minor else 0)
    except ValueError:
        return 0


class CCAClassQuerySet(models.QuerySet["CCAClass"]):
    def on(self, day: dt.date) -> CCAClassQuerySet:
        """The class versions in force on ``day`` (one per class number)."""
        return self.filter(effective_from__lte=day).filter(
            models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=day)
        )


class CCAClass(models.Model):
    """A Schedule II capital cost allowance class, effective-dated (module docstring)."""

    class_no = models.CharField(_("class"), max_length=5)
    description = models.CharField(_("description"), max_length=300)
    rate = models.DecimalField(
        _("rate (%)"),
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        help_text=_("The CCA rate in percent; empty for a straight-line class over a term."),
    )
    method = models.CharField(
        _("method"),
        max_length=2,
        choices=DepreciationMethod.choices,
        default=DepreciationMethod.DECLINING_BALANCE,
    )
    half_year_rule = models.BooleanField(_("half-year rule"), default=True)
    aii_eligible = models.BooleanField(_("AII eligible"), default=True)
    immediate_expensing_eligible = models.BooleanField(
        _("immediate expensing eligible"), default=True
    )
    cost_cap = models.DecimalField(
        _("cost limit"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        null=True,
        blank=True,
        help_text=_("The prescribed cost limit before sales tax (e.g. Class 10.1)."),
    )
    effective_from = models.DateField(_("effective from"))
    effective_to = models.DateField(_("effective to"), null=True, blank=True)
    sort_key = models.PositiveIntegerField(_("order"), default=0, editable=False)

    objects: ClassVar[Any] = CCAClassQuerySet.as_manager()

    class Meta:
        ordering = ("sort_key", "effective_from")
        verbose_name = _("CCA class")
        verbose_name_plural = _("CCA classes")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("class_no", "effective_from"), name="assets_ccaclass_unique_start"
            ),
            models.CheckConstraint(
                condition=models.Q(class_no__regex=CCA_CLASS_NO_PATTERN),
                name="assets_ccaclass_class_no_format",
            ),
            models.CheckConstraint(
                condition=models.Q(method__in=DepreciationMethod.values),
                name="assets_ccaclass_method_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(rate__isnull=True) | models.Q(rate__gt=0, rate__lte=100),
                name="assets_ccaclass_rate_range",
            ),
            models.CheckConstraint(
                condition=~models.Q(method=DepreciationMethod.DECLINING_BALANCE)
                | models.Q(rate__isnull=False),
                name="assets_ccaclass_db_needs_rate",
            ),
            models.CheckConstraint(
                condition=models.Q(cost_cap__isnull=True) | models.Q(cost_cap__gt=0),
                name="assets_ccaclass_cost_cap_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=models.F("effective_from")),
                name="assets_ccaclass_dates_ordered",
            ),
        ]

    def __str__(self) -> str:
        return self.label

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.clean()
        self.sort_key = cca_sort_key(self.class_no)
        super().save(*args, **kwargs)

    @property
    def rate_label(self) -> str:
        """``20 % declining balance``, ``straight-line over the term`` (Class 13)."""
        method = str(DepreciationMethod(self.method).label).lower()
        if self.rate is None:
            return str(_("%(method)s over the term") % {"method": method})
        rate = Decimal(self.rate).normalize()
        return f"{rate:f} % {method}"

    @property
    def label(self) -> str:
        """``Class 8 — furniture, fixtures, most equipment · 20 % declining balance``."""
        return f"{_('Class')} {self.class_no} — {self.description} · {self.rate_label}"

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str) -> None:
            errors.setdefault(field, []).append(ValidationError(message, code=code))

        self.class_no = (self.class_no or "").strip()
        self.description = " ".join((self.description or "").split())
        if not re.match(CCA_CLASS_NO_PATTERN, self.class_no):
            refuse(
                "class_no",
                _("Enter the class number as the CRA writes it, e.g. 8 or 10.1."),
                "assets.cca_class.class_no",
            )
        if not self.description:
            refuse(
                "description",
                _("Describe what the class holds."),
                "assets.cca_class.description_required",
            )
        if self.method not in DepreciationMethod.values:
            refuse(
                "method",
                _("Choose declining balance or straight-line."),
                "assets.cca_class.method",
            )
        if self.rate is not None and not Decimal(0) < Decimal(self.rate) <= Decimal(100):
            refuse("rate", _("Enter a rate above 0 % and up to 100 %."), "assets.cca_class.rate")
        elif self.rate is None and self.method == DepreciationMethod.DECLINING_BALANCE:
            refuse(
                "rate",
                _("A declining-balance class needs a rate."),
                "assets.cca_class.rate_required",
            )
        if self.cost_cap is not None and Decimal(self.cost_cap) <= 0:
            refuse("cost_cap", _("Enter a cost limit above zero."), "assets.cca_class.cost_cap")
        if self.effective_to is not None and self.effective_to < self.effective_from:
            refuse(
                "effective_to",
                _("The last day is before the first day."),
                "assets.cca_class.dates",
            )
        elif not errors.get("class_no") and self.effective_from is not None:
            overlapping = CCAClass.objects.filter(class_no=self.class_no).exclude(pk=self.pk)
            if self.effective_to is not None:
                overlapping = overlapping.filter(effective_from__lte=self.effective_to)
            overlapping = overlapping.filter(
                models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=self.effective_from)
            )
            other = overlapping.first()
            if other is not None:
                refuse(
                    "effective_from",
                    _(
                        "Class %(class_no)s already has a version in force from %(start)s: end "
                        "it the day before this one starts."
                    )
                    % {"class_no": self.class_no, "start": other.effective_from.isoformat()},
                    "assets.cca_class.overlap",
                )
        if errors:
            raise AssetsError(errors)

    def in_force_on(self, day: dt.date) -> bool:
        return self.effective_from <= day and (
            self.effective_to is None or day <= self.effective_to
        )


def class_on(class_no: str, day: dt.date) -> CCAClass | None:
    """The version of class ``class_no`` in force on ``day`` (None when the class doesn't apply
    then — not yet created, or ended)."""
    found: CCAClass | None = (
        CCAClass.objects.on(day).filter(class_no=class_no).order_by("-effective_from").first()
    )
    return found


# ---- book settings shared by asset types and assets ---------------------------------------------

#: The longest useful life accepted (100 years).
MAX_USEFUL_LIFE_MONTHS = 1200


def check_book_settings(
    refuse: Any,
    *,
    method: str,
    rate: Any,
    life_months: Any,
    prefix: str,
    fields: tuple[str, str, str],
    complete: bool = True,
) -> None:
    """The accounting-book method rules, for an asset type's defaults and an asset (I-01-T07):
    a known method; a rate above 0 % and up to 100 %; a useful life of 1 … 1,200 months; and,
    when ``complete`` (an asset type, an asset being registered), straight-line needs a useful
    life and declining balance a rate. ``fields`` names the (method, rate, life) fields the
    errors go to; ``prefix`` starts their codes (``assets.asset_type``)."""
    method_field, rate_field, life_field = fields
    if method not in DepreciationMethod.values:
        refuse(
            method_field,
            _("Choose straight-line or declining balance."),
            f"{prefix}.book_method",
        )
        return
    if rate is not None and not Decimal(0) < Decimal(rate) <= Decimal(100):
        refuse(rate_field, _("Enter a rate above 0 % and up to 100 %."), f"{prefix}.book_rate")
    if life_months is not None and not 0 < int(life_months) <= MAX_USEFUL_LIFE_MONTHS:
        refuse(
            life_field,
            _("Enter a useful life between 1 and 1,200 months."),
            f"{prefix}.useful_life",
        )
    if not complete:
        return
    if method == DepreciationMethod.STRAIGHT_LINE and life_months is None:
        refuse(
            life_field,
            _("Straight-line needs a useful life: enter it in months, e.g. 60 for five years."),
            f"{prefix}.useful_life_required",
        )
    if method == DepreciationMethod.DECLINING_BALANCE and rate is None:
        refuse(
            rate_field,
            _("Declining balance needs a rate: enter it in percent, e.g. 20."),
            f"{prefix}.book_rate_required",
        )


# ---- asset types (I-01-T04) ----------------------------------------------------------------------

#: Account sub-types an asset type's cost may sit in: tangible fixed assets and amortized
#: intangibles (software, licences).
COST_ACCOUNT_SUBTYPES = ("fixed_asset", "intangible")


class AssetType(AuditedModel, OrgOwnedModel):
    """A kind of fixed asset of the organisation and its accounts (module docstring)."""

    name = models.CharField(_("name"), max_length=120)
    cost_account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=_("cost account"),
    )
    accum_dep_account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=_("accumulated amortization account"),
    )
    dep_expense_account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=_("amortization expense account"),
    )
    default_book_method = models.CharField(
        _("default book method"),
        max_length=2,
        choices=DepreciationMethod.choices,
        default=DepreciationMethod.STRAIGHT_LINE,
    )
    default_book_rate = models.DecimalField(
        _("default book rate (%)"), max_digits=5, decimal_places=2, null=True, blank=True
    )
    default_useful_life_months = models.PositiveIntegerField(
        _("default useful life (months)"), null=True, blank=True
    )
    default_cca_class_no = models.CharField(_("default CCA class"), max_length=5, blank=True)
    template_key = models.CharField(_("template type"), max_length=40, blank=True, editable=False)

    class Meta:
        ordering = ("name",)
        verbose_name = _("asset type")
        verbose_name_plural = _("asset types")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation",
                Lower("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="assets_assettype_name_unique",
            ),
            models.UniqueConstraint(
                fields=("organisation", "template_key"),
                condition=models.Q(deleted_at__isnull=True) & ~models.Q(template_key=""),
                name="assets_assettype_template_key_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(default_book_method__in=DepreciationMethod.values),
                name="assets_assettype_method_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(default_book_rate__isnull=True)
                | models.Q(default_book_rate__gt=0, default_book_rate__lte=100),
                name="assets_assettype_rate_range",
            ),
            models.CheckConstraint(
                condition=models.Q(default_useful_life_months__isnull=True)
                | models.Q(
                    default_useful_life_months__gt=0,
                    default_useful_life_months__lte=MAX_USEFUL_LIFE_MONTHS,
                ),
                name="assets_assettype_life_range",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.name = " ".join((self.name or "").split())
        self.default_cca_class_no = (self.default_cca_class_no or "").strip()
        update_fields = kwargs.get("update_fields")
        if update_fields is None or set(update_fields) - {"updated_at", "deleted_at"}:
            self.clean()
        super().save(*args, **kwargs)

    def audit_label(self) -> str:
        return self.name

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str) -> None:
            errors.setdefault(field, []).append(ValidationError(message, code=code))

        if not self.name:
            refuse("name", _("Give the asset type a name."), "assets.asset_type.name_required")
        else:
            taken = (
                AssetType._base_manager.filter(
                    organisation_id=self.organisation_id,
                    name__iexact=self.name,
                    deleted_at__isnull=True,
                )
                .exclude(pk=self.pk)
                .exists()
            )
            if taken:
                refuse(
                    "name",
                    _("There is already an asset type called %(name)s.") % {"name": self.name},
                    "assets.asset_type.name_taken",
                )
        self._clean_accounts(refuse)
        check_book_settings(
            refuse,
            method=self.default_book_method,
            rate=self.default_book_rate,
            life_months=self.default_useful_life_months,
            prefix="assets.asset_type",
            fields=("default_book_method", "default_book_rate", "default_useful_life_months"),
        )
        if (
            self.default_cca_class_no
            and not CCAClass.objects.filter(class_no=self.default_cca_class_no).exists()
        ):
            refuse(
                "default_cca_class_no",
                _("There is no CCA class %(class_no)s.") % {"class_no": self.default_cca_class_no},
                "assets.asset_type.cca_class",
            )
        if errors:
            raise AssetsError(errors)

    def _clean_accounts(self, refuse: Any) -> None:
        """Each account is of this organisation, not archived, and of the kind its role needs."""
        from numo9.ledger.models import AccountSubtype, AccountType

        rules: tuple[tuple[str, Any, Any, str], ...] = (
            (
                "cost_account",
                lambda a: a.subtype in COST_ACCOUNT_SUBTYPES,
                _(
                    "%(account)s can't hold the cost of an asset: choose a Fixed asset or "
                    "Intangible asset account."
                ),
                "assets.asset_type.cost_account_type",
            ),
            (
                "accum_dep_account",
                lambda a: a.subtype == AccountSubtype.ACCUMULATED_AMORTISATION,
                _(
                    "%(account)s can't hold accumulated amortization: choose an Accumulated "
                    "amortization account."
                ),
                "assets.asset_type.accum_dep_account_type",
            ),
            (
                "dep_expense_account",
                lambda a: a.type == AccountType.EXPENSE,
                _(
                    "%(account)s can't take amortization expense: choose an Expense account, "
                    "e.g. Amortization of tangible assets."
                ),
                "assets.asset_type.dep_expense_account_type",
            ),
        )
        for field, fits, message, code in rules:
            if getattr(self, f"{field}_id") is None:
                refuse(
                    field,
                    _("Choose the account."),
                    f"assets.asset_type.{field}_required",
                )
                continue
            account = getattr(self, field)
            if account.organisation_id != self.organisation_id or account.deleted_at is not None:
                refuse(
                    field,
                    _("Choose an account of this organisation."),
                    f"assets.asset_type.{field}",
                )
            elif account.is_archived:
                refuse(
                    field,
                    _("%(account)s is archived: choose an active account.")
                    % {"account": str(account)},
                    f"assets.asset_type.{field}_archived",
                )
            elif not fits(account):
                refuse(field, message % {"account": str(account)}, code)


# ---- fixed assets (I-01-T06) -------------------------------------------------------------------

#: An asset number: a letter or digit, then letters, digits, ".", "_", "/" or "-" (20 at most).
ASSET_NUMBER_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,19}$"
ASSET_NUMBER_PREFIX = "FA-"


class AssetStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    REGISTERED = "registered", _("Registered")
    DISPOSED = "disposed", _("Disposed")


class Convention(models.TextChoices):
    """When amortization starts in the in-service month (accounting book)."""

    FULL_MONTH = "full_month", _("Full month")
    HALF_MONTH = "half_month", _("Half month")


class FixedAsset(AuditedModel, OrgOwnedModel):
    """An asset of the register with its accounting-book and tax-book settings (module
    docstring)."""

    number = models.CharField(_("number"), max_length=20, blank=True)
    name = models.CharField(_("name"), max_length=200)
    asset_type = models.ForeignKey(
        AssetType, on_delete=models.PROTECT, related_name="assets", verbose_name=_("asset type")
    )
    serial_number = models.CharField(_("serial number"), max_length=100, blank=True)
    location = models.CharField(_("location"), max_length=200, blank=True)
    purchase_date = models.DateField(_("purchase date"), null=True, blank=True)
    in_service_date = models.DateField(_("in-service date"), null=True, blank=True)
    cost = models.DecimalField(
        _("cost"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, default=Decimal("0.00")
    )
    residual_value = models.DecimalField(
        _("residual value"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        default=Decimal("0.00"),
    )
    book_method = models.CharField(
        _("book method"),
        max_length=2,
        choices=DepreciationMethod.choices,
        default=DepreciationMethod.STRAIGHT_LINE,
    )
    book_rate = models.DecimalField(
        _("book rate (%)"), max_digits=5, decimal_places=2, null=True, blank=True
    )
    useful_life_months = models.PositiveIntegerField(
        _("useful life (months)"), null=True, blank=True
    )
    convention = models.CharField(
        _("convention"), max_length=10, choices=Convention.choices, default=Convention.FULL_MONTH
    )
    cca_class = models.ForeignKey(
        CCAClass,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("CCA class"),
    )
    half_year_rule = models.BooleanField(_("half-year rule"), default=True)
    aii_flag = models.BooleanField(_("accelerated investment incentive"), default=False)
    immediate_expensing = models.BooleanField(_("immediate expensing"), default=False)
    status = models.CharField(
        _("status"), max_length=10, choices=AssetStatus.choices, default=AssetStatus.DRAFT
    )
    source_bill_line = models.ForeignKey(
        "purchases.BillLine",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="fixed_assets",
        verbose_name=_("source bill line"),
    )
    opening_accum_dep = models.DecimalField(
        _("opening accumulated amortization"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        default=Decimal("0.00"),
    )
    # I-01-T10: the journal line the asset's cost was posted by when it didn't come from a bill
    # (a manual journal, C-02/C-03). Journal lines have a composite key (partitioned table,
    # ADR-0003), so the link is the entry plus the line's id, as for reconciled lines.
    source_entry = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="fixed_assets",
        verbose_name=_("source journal"),
    )
    source_line_id = models.BigIntegerField(_("source journal line ID"), null=True, blank=True)
    registered_at = models.DateTimeField(_("registered at"), null=True, blank=True)
    registered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("registered by"),
    )

    class Meta:
        ordering = ("number",)
        verbose_name = _("fixed asset")
        verbose_name_plural = _("fixed assets")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation",
                Lower("number"),
                condition=models.Q(deleted_at__isnull=True),
                name="assets_fixedasset_number_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(number__regex=ASSET_NUMBER_PATTERN),
                name="assets_fixedasset_number_format",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=AssetStatus.values),
                name="assets_fixedasset_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(book_method__in=DepreciationMethod.values),
                name="assets_fixedasset_method_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(convention__in=Convention.values),
                name="assets_fixedasset_convention_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(cost__gte=0, residual_value__gte=0, opening_accum_dep__gte=0),
                name="assets_fixedasset_amounts_not_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(book_rate__isnull=True)
                | models.Q(book_rate__gt=0, book_rate__lte=100),
                name="assets_fixedasset_rate_range",
            ),
            models.CheckConstraint(
                condition=models.Q(useful_life_months__isnull=True)
                | models.Q(
                    useful_life_months__gt=0, useful_life_months__lte=MAX_USEFUL_LIFE_MONTHS
                ),
                name="assets_fixedasset_life_range",
            ),
            models.CheckConstraint(
                condition=models.Q(purchase_date__isnull=True)
                | models.Q(in_service_date__isnull=True)
                | models.Q(in_service_date__gte=models.F("purchase_date")),
                name="assets_fixedasset_dates_ordered",
            ),
            models.CheckConstraint(
                condition=models.Q(status=AssetStatus.DRAFT) | models.Q(cost__gt=0),
                name="assets_fixedasset_registered_cost_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(source_entry__isnull=True, source_line_id__isnull=True)
                | models.Q(source_entry__isnull=False, source_line_id__isnull=False),
                name="assets_fixedasset_source_line_pair",
            ),
            models.CheckConstraint(
                condition=models.Q(source_bill_line__isnull=True)
                | models.Q(source_entry__isnull=True),
                name="assets_fixedasset_one_source",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "status"), name="assets_fixedasset_status_idx"),
            models.Index(fields=("organisation", "asset_type"), name="assets_fixedasset_type_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.number} · {self.name}" if self.number else self.name

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.number = (self.number or "").strip()
        self.name = " ".join((self.name or "").split())
        if not self.number and self.organisation_id is not None:
            self.number = next_asset_number(self.organisation_id)
        update_fields = kwargs.get("update_fields")
        if update_fields is None or set(update_fields) - {"updated_at", "deleted_at"}:
            self.clean()
        super().save(*args, **kwargs)

    def audit_label(self) -> str:
        return str(self)

    @property
    def is_draft(self) -> bool:
        return self.status == AssetStatus.DRAFT

    def clean(self) -> None:
        from .validation import asset_errors

        errors = asset_errors(self)
        if errors:
            raise AssetsError(errors)


def next_asset_number(organisation_id: int) -> str:
    """The next free ``FA-0001``-style number of the organisation (live and deleted assets
    count, so a number is never reused)."""
    numbers = FixedAsset._base_manager.filter(
        organisation_id=organisation_id, number__istartswith=ASSET_NUMBER_PREFIX
    ).values_list("number", flat=True)
    highest = 0
    for number in numbers:
        tail = number[len(ASSET_NUMBER_PREFIX) :]
        if tail.isdigit():
            highest = max(highest, int(tail))
    return f"{ASSET_NUMBER_PREFIX}{highest + 1:04d}"


# ---- depreciation runs (I-02-T04): defined in their own module, registered here ------------------

from .run_models import (  # noqa: E402
    AssetSettings,
    DepreciationLine,
    DepreciationRun,
    RunSource,
    RunStatus,
)

__all__ = ["AssetSettings", "DepreciationLine", "DepreciationRun", "RunSource", "RunStatus"]

# ---- client depreciation templates (I-04-T02): their own module, registered here ----------------

from .template_models import (  # noqa: E402
    DepreciationTemplate,
    TemplateRow,
    TemplateScope,
    TemplateStatus,
    TemplateVersion,
)

__all__ += [
    "DepreciationTemplate",
    "TemplateRow",
    "TemplateScope",
    "TemplateStatus",
    "TemplateVersion",
]

# ---- the CCA claim (I-03): UCC pools and claim sets, their own module, registered here ----------

from .cca_models import (  # noqa: E402
    CCAClaimSet,
    CCAPool,
    ClaimStatus,
    LossCarryForward,
    OpeningSource,
)

__all__ += ["CCAClaimSet", "CCAPool", "ClaimStatus", "LossCarryForward", "OpeningSource"]

# ---- disposals (I-05-T02): their own module, registered here ------------------------------------

from .disposal_models import AssetDisposal, DisposalKind, DisposalStatus  # noqa: E402

__all__ += ["AssetDisposal", "DisposalKind", "DisposalStatus"]
