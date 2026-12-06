"""Earnings, deductions, benefits and employer contributions (N-03).

Imported by ``numo9.payroll.models`` (Django finds the models there), like the pay-run models.
Every model here is organisation data (``OrgOwnedModel``, row-level security) except the slip
box / code reference table (``T4BoxCode``), which is platform data.

``PayItemType`` (N-03-T02) — what one kind of pay item is, how it is calculated, taxed and
reported:

- ``code`` — a stable slug, unique in the organisation among live types (``overtime_1_5``); it
  becomes the ``PayRunItem.code`` of the items the type produces (the GL mapping and N-04 read
  codes); ``name`` and ``description`` are what people read;
- ``category`` — earning, pre-tax deduction, post-tax deduction, taxable benefit, non-taxable
  reimbursement or employer contribution (``PayItemCategory``); it decides the pay-run item kind
  (``kind``: a cash taxable benefit is paid like an earning, a non-cash one is a benefit);
- treatment flags — ``taxable_federal``, ``taxable_provincial``, ``taxable_quebec`` (for a
  deduction: the income-tax bases it **reduces**), ``pensionable`` (CPP / QPP), ``insurable``
  (EI), ``qpip_insurable``, ``vacationable`` (counts toward vacation pay), ``non_cash`` (a
  benefit in kind) and ``insurable_with_cash_pay`` (a non-cash benefit that is EI-insurable only
  when cash pay is paid in the same period — board and lodging);
- calculation — ``calc_method`` fixed amount, hours × rate × ``multiplier``, % of a base
  (``percent_base``: gross, regular pay, vacationable earnings, or another type's items
  ``base_type`` — an RRSP match), or a ``formula`` handler (automobile, group term life,
  housing, allowance, employer health tax, workers' compensation, RRSP match);
- ``gl_account`` — the account its items post to (wins over the payroll GL mapping);
- reporting — ``t4_box`` (14, 16 … 56: the box it is reported in), ``t4_code`` (other-information
  code 30, 34, 40, 42 …: box 14 includes the amount as well), ``t4a_box``, ``rl1_box`` (Québec
  RL-1 box A … W) and ``not_reported`` (an explicit "not on any slip");
- ``is_system`` — seeded by Numo9 (N-03-T04): the treatment is locked, the name, account and
  activity can change; ``active`` — inactive types keep their history but take no new items.

Changes are audited (A-04); a type is archived (soft delete), never deleted.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

from .run_models import PayItemKind


class PayItemCategory(models.TextChoices):
    EARNING = "earning", _("Earning")
    PRE_TAX_DEDUCTION = "pre_tax_deduction", _("Pre-tax deduction")
    POST_TAX_DEDUCTION = "post_tax_deduction", _("Post-tax deduction")
    TAXABLE_BENEFIT = "taxable_benefit", _("Taxable benefit")
    REIMBURSEMENT = "reimbursement", _("Non-taxable reimbursement")
    EMPLOYER_CONTRIBUTION = "employer_contribution", _("Employer contribution")


DEDUCTION_CATEGORIES: frozenset[str] = frozenset(
    {PayItemCategory.PRE_TAX_DEDUCTION, PayItemCategory.POST_TAX_DEDUCTION}
)


class CalcMethod(models.TextChoices):
    FIXED = "fixed", _("Fixed amount")
    HOURS = "hours", _("Hours × rate × multiplier")
    PERCENT = "percent", _("Percentage of a base")
    FORMULA = "formula", _("Formula")


class PercentBase(models.TextChoices):
    GROSS = "gross", _("Gross earnings")
    REGULAR = "regular", _("Regular pay")
    VACATIONABLE = "vacationable", _("Vacationable earnings")
    ITEM_TYPE = "item_type", _("Another pay item")


class Formula(models.TextChoices):
    AUTOMOBILE = "automobile", _("Automobile standby charge and operating benefit")
    GROUP_TERM_LIFE = "group_term_life", _("Group term life insurance premiums")
    HOUSING = "housing", _("Board and lodging")
    ALLOWANCE = "allowance", _("Allowance")
    EHT = "eht", _("Employer health tax")
    WORKERS_COMP = "workers_comp", _("Workers' compensation")
    RRSP_MATCH = "rrsp_match", _("RRSP match")


#: The treatment flags, in display order.
TREATMENT_FLAGS: tuple[str, ...] = (
    "taxable_federal",
    "taxable_provincial",
    "taxable_quebec",
    "pensionable",
    "insurable",
    "qpip_insurable",
    "vacationable",
    "non_cash",
    "insurable_with_cash_pay",
)
#: What a system type keeps (N-03-T04): its treatment, calculation and reporting.
LOCKED_ON_SYSTEM: tuple[str, ...] = (
    "code",
    "category",
    *TREATMENT_FLAGS,
    "calc_method",
    "percent_base",
    "formula",
    "t4_box",
    "t4_code",
    "t4a_box",
    "rl1_box",
    "not_reported",
)


class PayItemTypeError(ValidationError):
    """A refused pay item type: ``{field: [error]}`` with ``payroll.item_type.…`` codes."""


def _flag(label: Any, help_text: Any = "") -> Any:
    return models.BooleanField(label, default=False, help_text=help_text)


class PayItemType(AuditedModel, OrgOwnedModel):
    """One kind of earning, deduction, benefit or employer contribution (module docstring)."""

    code = models.SlugField(_("code"), max_length=40)
    name = models.CharField(_("name"), max_length=100)
    description = models.CharField(_("description"), max_length=300, blank=True)
    category = models.CharField(_("category"), max_length=24, choices=PayItemCategory.choices)
    taxable_federal = _flag(_("taxable — federal"))
    taxable_provincial = _flag(_("taxable — provincial"))
    taxable_quebec = _flag(_("taxable — Québec"))
    pensionable = _flag(_("CPP / QPP pensionable"))
    insurable = _flag(_("EI insurable"))
    qpip_insurable = _flag(_("QPIP insurable"))
    vacationable = _flag(_("vacationable"), _("Counts toward vacation pay."))
    non_cash = _flag(_("non-cash"), _("A benefit in kind: not paid in cash."))
    insurable_with_cash_pay = _flag(
        _("EI insurable when cash pay is paid"),
        _("Board and lodging: insurable when cash pay is paid in the same period."),
    )
    calc_method = models.CharField(
        _("calculation"), max_length=10, choices=CalcMethod.choices, default=CalcMethod.FIXED
    )
    multiplier = models.DecimalField(
        _("multiplier"),
        max_digits=6,
        decimal_places=4,
        default=Decimal("1"),
        help_text=_("Hours × rate × this (1.5 for time and a half)."),
    )
    percent_base = models.CharField(
        _("percentage of"), max_length=14, choices=PercentBase.choices, blank=True
    )
    base_type = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("base pay item"),
    )
    formula = models.CharField(_("formula"), max_length=20, choices=Formula.choices, blank=True)
    gl_account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("GL account"),
    )
    t4_box = models.CharField(_("T4 box"), max_length=4, blank=True)
    t4_code = models.CharField(_("T4 other-information code"), max_length=4, blank=True)
    t4a_box = models.CharField(_("T4A box"), max_length=4, blank=True)
    rl1_box = models.CharField(_("RL-1 box"), max_length=4, blank=True)
    not_reported = models.BooleanField(
        _("not reported on a slip"),
        default=False,
        help_text=_("Chosen explicitly: no T4, T4A or RL-1 box."),
    )
    is_system = models.BooleanField(_("system type"), default=False, editable=False)
    active = models.BooleanField(_("active"), default=True)
    sort = models.PositiveSmallIntegerField(_("order"), default=100)

    class Meta:
        ordering = ("sort", "name", "id")
        verbose_name = _("pay item type")
        verbose_name_plural = _("pay item types")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation",
                Lower("code"),
                condition=models.Q(deleted_at__isnull=True),
                name="payroll_itemtype_code_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(category__in=PayItemCategory.values),
                name="payroll_itemtype_category_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(calc_method__in=CalcMethod.values),
                name="payroll_itemtype_calc_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(multiplier__gt=0), name="payroll_itemtype_multiplier_positive"
            ),
            models.CheckConstraint(
                condition=~models.Q(calc_method=CalcMethod.PERCENT) | ~models.Q(percent_base=""),
                name="payroll_itemtype_percent_has_base",
            ),
            models.CheckConstraint(
                condition=~models.Q(calc_method=CalcMethod.FORMULA) | ~models.Q(formula=""),
                name="payroll_itemtype_formula_named",
            ),
            models.CheckConstraint(
                condition=~models.Q(percent_base=PercentBase.ITEM_TYPE)
                | models.Q(base_type__isnull=False),
                name="payroll_itemtype_base_type_named",
            ),
            # Reported in a box / code, or explicitly not reported — never both.
            models.CheckConstraint(
                condition=~models.Q(not_reported=True)
                | models.Q(t4_box="", t4_code="", t4a_box="", rl1_box=""),
                name="payroll_itemtype_not_reported_empty",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def kind(self) -> str:
        """The ``PayRunItem.kind`` its items take."""
        category = self.category
        if category == PayItemCategory.EARNING:
            return PayItemKind.EARNING
        if category in DEDUCTION_CATEGORIES:
            return PayItemKind.DEDUCTION
        if category == PayItemCategory.TAXABLE_BENEFIT:
            return PayItemKind.BENEFIT if self.non_cash else PayItemKind.EARNING
        if category == PayItemCategory.REIMBURSEMENT:
            return PayItemKind.REIMBURSEMENT
        return PayItemKind.EMPLOYER

    @property
    def is_taxable(self) -> bool:
        """Adds to an income-tax base (deductions reduce one instead)."""
        return self.category not in DEDUCTION_CATEGORIES and (
            self.taxable_federal or self.taxable_provincial or self.taxable_quebec
        )

    def _normalise(self) -> None:
        self.name = " ".join((self.name or "").split())
        self.code = (self.code or "").strip().lower()
        for box in ("t4_box", "t4_code", "t4a_box", "rl1_box"):
            setattr(self, box, (getattr(self, box) or "").strip().upper())

    def clean_fields(self, exclude: Any = None) -> None:
        self._normalise()
        super().clean_fields(exclude=exclude)

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, rule: str, **params: Any) -> None:
            errors.setdefault(field, []).append(
                ValidationError(message, code=rule, params=params or None)
            )

        self._normalise()
        if not self.name:
            refuse("name", _("Give the pay item type a name."), "payroll.item_type.name")
        if not self.code:
            refuse("code", _("Give the pay item type a code."), "payroll.item_type.code")
        elif self._code_taken():
            refuse(
                "code",
                _("There's already a pay item type with the code %(code)s."),
                "payroll.item_type.code_taken",
                code=self.code,
            )
        if self.calc_method == CalcMethod.PERCENT and not self.percent_base:
            refuse(
                "percent_base",
                _("Say what the percentage applies to (gross, regular pay, …)."),
                "payroll.item_type.percent_base",
            )
        if self.percent_base == PercentBase.ITEM_TYPE and self.base_type_id is None:
            refuse(
                "base_type",
                _("Choose the pay item the percentage applies to."),
                "payroll.item_type.base_type",
            )
        if self.base_type_id is not None and self.pk and self.base_type_id == self.pk:
            refuse(
                "base_type",
                _("A pay item can't be a percentage of itself."),
                "payroll.item_type.base_type_self",
            )
        if self.calc_method == CalcMethod.FORMULA and not self.formula:
            refuse("formula", _("Choose the formula."), "payroll.item_type.formula")
        if self.multiplier is not None and self.multiplier <= 0:
            refuse(
                "multiplier",
                _("The multiplier is above zero (1.5 for time and a half)."),
                "payroll.item_type.multiplier",
            )
        if self.not_reported and (self.t4_box or self.t4_code or self.t4a_box or self.rl1_box):
            refuse(
                "not_reported",
                _("Either choose the slip boxes or mark the item as not reported — not both."),
                "payroll.item_type.reported_and_not",
            )
        from .item_rules import treatment_errors  # N-03-T05

        for field, message, rule, params in treatment_errors(self):
            refuse(field, message, rule, **params)
        if errors:
            raise PayItemTypeError(errors)

    def _code_taken(self) -> bool:
        others = PayItemType._base_manager.filter(
            organisation_id=self.organisation_id, code__iexact=self.code, deleted_at__isnull=True
        )
        if self.pk:
            others = others.exclude(pk=self.pk)
        return others.exists()


# ---- slip boxes and codes (N-03-T03) -------------------------------------------------------------


class SlipType(models.TextChoices):
    T4 = "T4", _("T4")
    T4A = "T4A", _("T4A")
    RL1 = "RL1", _("RL-1")


class BoxKind(models.TextChoices):
    BOX = "box", _("Box")
    CODE = "code", _("Other-information code")


class T4BoxCode(models.Model):
    """A box or other-information code of a T4, T4A or RL-1 slip (N-03-T03) — platform reference
    data, the same for every organisation, seeded from ``data/slip_box_codes.json``
    (``numo9.payroll.box_codes``):

    - ``slip`` / ``kind`` (box or other-information code) / ``code`` (``14``, ``40``, ``048``,
      ``A``): unique per slip;
    - ``title`` and ``description`` in English with their French text (``title_fr``,
      ``description_fr``) — the picker shows the user's language and searches both;
    - ``included_in`` — the box that already includes the amount (T4 code 40 → box 14, RL-1 box
      W → box A); ``active`` — retired codes stay for history but aren't offered.
    """

    slip = models.CharField(_("slip"), max_length=4, choices=SlipType.choices)
    kind = models.CharField(_("kind"), max_length=4, choices=BoxKind.choices)
    code = models.CharField(_("code"), max_length=6)
    title = models.CharField(_("title"), max_length=200)
    title_fr = models.CharField(_("title (French)"), max_length=200)
    description = models.CharField(_("description"), max_length=300, blank=True)
    description_fr = models.CharField(_("description (French)"), max_length=300, blank=True)
    included_in = models.CharField(_("included in box"), max_length=4, blank=True)
    sort = models.PositiveSmallIntegerField(_("order"), default=0)
    active = models.BooleanField(_("active"), default=True)

    class Meta:
        ordering = ("slip", "kind", "sort", "code")
        verbose_name = _("slip box or code")
        verbose_name_plural = _("slip boxes and codes")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=("slip", "code"), name="payroll_boxcode_unique"),
            models.CheckConstraint(
                condition=models.Q(slip__in=SlipType.values), name="payroll_boxcode_slip_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(kind__in=BoxKind.values), name="payroll_boxcode_kind_valid"
            ),
            # Only T4 has other-information codes.
            models.CheckConstraint(
                condition=models.Q(kind=BoxKind.BOX) | models.Q(slip=SlipType.T4),
                name="payroll_boxcode_codes_on_t4",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_slip_display()} {self.code} — {self.title}"

    def title_in(self, language: str | None) -> str:
        return self.title_fr if (language or "").lower().startswith("fr") else self.title

    def description_in(self, language: str | None) -> str:
        french = (language or "").lower().startswith("fr")
        return self.description_fr if french else self.description


# ---- pay items per worker (N-03-T06) -------------------------------------------------------------


class PayItemFrequency(models.TextChoices):
    EVERY_PAY = "every_pay", _("Every pay")
    MONTHLY = "monthly", _("Monthly (first pay of the month)")
    ONCE = "once", _("Once")


class WorkerPayItemError(ValidationError):
    """A refused pay item assignment: ``{field: [error]}`` with ``payroll.pay_item.…`` codes."""


class WorkerPayItem(AuditedModel, OrgOwnedModel):
    """A recurring earning, deduction, benefit or contribution of one worker (N-03-T06), in force
    from ``effective_from`` to ``effective_to`` (both included; empty = until changed):

    - ``item_type`` — its ``PayItemType`` (treatment, calculation, slip boxes);
    - by the type's calculation: ``amount`` (fixed: per pay, per month or once), ``quantity`` ×
      ``rate`` (hours × hourly rate — the worker's own hourly rate when empty — × the type's
      multiplier), ``rate`` as a percentage (4 = 4 % of the type's base), or ``inputs`` of a
      formula (the automobile calculator's cost, days, kilometres…) with ``amount`` as the
      result per pay when it was worked out in advance;
    - ``frequency`` — every pay, monthly (the first regular pay of each calendar month) or once
      (the first pay in force, then never again);
    - ``note``.

    A change is a new row (the audit log keeps old → new, gap-37); rows of the same worker and
    type never overlap, except one-off items. Archived (soft delete), never deleted.
    """

    worker = models.ForeignKey(
        "people.Worker",
        on_delete=models.PROTECT,
        related_name="pay_items",
        verbose_name=_("employee"),
    )
    item_type = models.ForeignKey(
        PayItemType,
        on_delete=models.PROTECT,
        related_name="assignments",
        verbose_name=_("pay item type"),
    )
    amount = models.DecimalField(
        _("amount"), max_digits=18, decimal_places=2, null=True, blank=True
    )
    quantity = models.DecimalField(
        _("hours or quantity"), max_digits=10, decimal_places=2, null=True, blank=True
    )
    rate = models.DecimalField(
        _("rate"),
        max_digits=14,
        decimal_places=4,
        null=True,
        blank=True,
        help_text=_("Hourly rate, or the percentage (4 for 4 %)."),
    )
    frequency = models.CharField(
        _("frequency"),
        max_length=10,
        choices=PayItemFrequency.choices,
        default=PayItemFrequency.EVERY_PAY,
    )
    effective_from = models.DateField(_("from"))
    effective_to = models.DateField(_("to"), null=True, blank=True)
    inputs = models.JSONField(_("calculator inputs"), default=dict, blank=True)
    note = models.CharField(_("note"), max_length=300, blank=True)

    class Meta:
        ordering = ("worker", "item_type__sort", "effective_from", "id")
        verbose_name = _("pay item")
        verbose_name_plural = _("pay items")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=models.F("effective_from")),
                name="payroll_payitem_dates",
            ),
            models.CheckConstraint(
                condition=models.Q(frequency__in=PayItemFrequency.values),
                name="payroll_payitem_frequency_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__isnull=True) | models.Q(quantity__gte=0),
                name="payroll_payitem_quantity_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(rate__isnull=True) | models.Q(rate__gte=0),
                name="payroll_payitem_rate_positive",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("worker", "effective_from"), name="payroll_payitem_worker_from"),
        ]

    def __str__(self) -> str:
        return f"{self.worker} · {self.item_type}"

    @property
    def worker_public_id(self) -> Any:
        """The worker's public id (the API route ``workers/<worker>/pay-items/<id>``)."""
        return self.worker.public_id

    def in_force(self, start: Any, end: Any | None = None) -> bool:
        """In force on at least one day from ``start`` to ``end`` (both included)."""
        end = end or start
        return self.effective_from <= end and (
            self.effective_to is None or self.effective_to >= start
        )

    def status_on(self, day: Any) -> str:
        """``current``, ``scheduled`` (starts later) or ``ended`` on ``day``."""
        if self.effective_from > day:
            return "scheduled"
        if self.effective_to is not None and self.effective_to < day:
            return "ended"
        return "current"

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, rule: str, **params: Any) -> None:
            errors.setdefault(field, []).append(
                ValidationError(message, code=rule, params=params or None)
            )

        kind = self.item_type if self.item_type_id else None
        if self.effective_from and self.effective_to and self.effective_to < self.effective_from:
            refuse(
                "effective_to", _("The item can't end before it starts."), "payroll.pay_item.dates"
            )
        if kind is not None:
            if kind.organisation_id != self.organisation_id or kind.deleted_at is not None:
                refuse(
                    "item_type",
                    _("Choose a pay item type of this organisation."),
                    "payroll.pay_item.item_type",
                )
            elif not kind.active and self._state.adding:
                refuse(
                    "item_type",
                    _("%(name)s is inactive: it takes no new pay items."),
                    "payroll.pay_item.inactive_type",
                    name=kind.name,
                )
            self._check_values(kind, refuse)
        if self.worker_id and self.worker.organisation_id != self.organisation_id:
            refuse(
                "worker", _("Choose an employee of this organisation."), "payroll.pay_item.worker"
            )
        if not errors and kind is not None and self._overlaps():
            refuse(
                "effective_from",
                _(
                    "%(worker)s already has %(name)s in force on some of these days. End the "
                    "current one first: a change is a new row."
                ),
                "payroll.pay_item.overlap",
                worker=str(self.worker),
                name=kind.name,
            )
        if errors:
            raise WorkerPayItemError(errors)

    def _check_values(self, kind: PayItemType, refuse: Any) -> None:
        method = kind.calc_method
        if method == CalcMethod.FIXED and self.amount is None:
            refuse("amount", _("Enter the amount."), "payroll.pay_item.amount")
        if method == CalcMethod.HOURS and self.quantity is None:
            refuse("quantity", _("Enter the hours."), "payroll.pay_item.quantity")
        if method == CalcMethod.PERCENT:
            if self.rate is None:
                refuse("rate", _("Enter the percentage (4 for 4 %)."), "payroll.pay_item.rate")
            elif not Decimal("0") < Decimal(self.rate) <= Decimal("100"):
                refuse(
                    "rate",
                    _("The percentage is above 0 and at most 100."),
                    "payroll.pay_item.rate_range",
                )
        if self.amount is not None and self.amount < 0 and kind.category != PayItemCategory.EARNING:
            refuse(
                "amount",
                _("Enter a positive amount: the category says whether it's paid or deducted."),
                "payroll.pay_item.negative",
            )
        if not isinstance(self.inputs, dict):
            refuse(
                "inputs",
                _("The calculator inputs are a set of named values."),
                "payroll.pay_item.inputs",
            )

    def _overlaps(self) -> bool:
        if self.frequency == PayItemFrequency.ONCE or self.effective_from is None:
            return False
        others = WorkerPayItem._base_manager.filter(
            worker_id=self.worker_id,
            item_type_id=self.item_type_id,
            deleted_at__isnull=True,
        ).exclude(frequency=PayItemFrequency.ONCE)
        if self.pk:
            others = others.exclude(pk=self.pk)
        if self.effective_to is not None:
            others = others.filter(effective_from__lte=self.effective_to)
        return others.filter(
            models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=self.effective_from)
        ).exists()


# ---- employer contribution rates (N-03-T11) ------------------------------------------------------


class EmployerContributionRateError(ValidationError):
    """A refused rate row: ``{field: [error]}`` with ``payroll.employer_rate.…`` codes."""


class EmployerContributionRate(AuditedModel, OrgOwnedModel):
    """The rate and thresholds of an employer contribution type in a province, effective-dated
    (N-03-T11) — data the organisation enters (its WSIB / WCB rate) or confirms (a seeded
    employer health tax):

    - ``item_type`` — an employer contribution type with the ``eht``, ``workers_comp`` or
      ``rrsp_match`` formula; ``jurisdiction`` — the province or territory of employment (empty:
      every province);
    - ``rate`` — a fraction: EHT 0.0195 of remuneration; WCB 0.013 = 1.30 per 100.00 of
      assessable earnings; RRSP match 0.5 of the employee's RRSP deduction;
    - ``annual_exemption`` — EHT: the employer's yearly remuneration that is exempt;
      ``max_assessable`` — WCB: the yearly maximum assessable earnings per worker;
      ``annual_cap`` — RRSP match: the most matched per worker in a year; ``cap_percent_of_gross``
      — RRSP match: the most matched in a pay, as a fraction of gross pay;
    - ``effective_from`` / ``effective_to``; ``source``, ``confirmed`` (seeded rows stay
      unconfirmed until someone confirms them).

    Rows of the same type and jurisdiction never overlap.
    """

    item_type = models.ForeignKey(
        PayItemType,
        on_delete=models.PROTECT,
        related_name="employer_rates",
        verbose_name=_("employer contribution"),
    )
    jurisdiction = models.CharField(_("province or territory"), max_length=2, blank=True)
    rate = models.DecimalField(_("rate"), max_digits=10, decimal_places=6)
    annual_exemption = models.DecimalField(
        _("annual exemption"), max_digits=18, decimal_places=2, null=True, blank=True
    )
    max_assessable = models.DecimalField(
        _("maximum assessable earnings per worker"),
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
    )
    annual_cap = models.DecimalField(
        _("annual cap per worker"), max_digits=18, decimal_places=2, null=True, blank=True
    )
    cap_percent_of_gross = models.DecimalField(
        _("cap per pay (share of gross)"), max_digits=10, decimal_places=6, null=True, blank=True
    )
    effective_from = models.DateField(_("from"))
    effective_to = models.DateField(_("to"), null=True, blank=True)
    source = models.CharField(_("source"), max_length=300, blank=True)
    confirmed = models.BooleanField(_("confirmed"), default=False)

    class Meta:
        ordering = ("item_type", "jurisdiction", "effective_from", "id")
        verbose_name = _("employer contribution rate")
        verbose_name_plural = _("employer contribution rates")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(rate__gte=0, rate__lte=1), name="payroll_emprate_rate_fraction"
            ),
            models.CheckConstraint(
                condition=models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=models.F("effective_from")),
                name="payroll_emprate_dates",
            ),
            models.CheckConstraint(
                condition=models.Q(cap_percent_of_gross__isnull=True)
                | models.Q(cap_percent_of_gross__gte=0, cap_percent_of_gross__lte=1),
                name="payroll_emprate_cap_fraction",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(annual_exemption__isnull=True) | models.Q(annual_exemption__gte=0)
                )
                & (models.Q(max_assessable__isnull=True) | models.Q(max_assessable__gte=0))
                & (models.Q(annual_cap__isnull=True) | models.Q(annual_cap__gte=0)),
                name="payroll_emprate_amounts_positive",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.item_type} {self.jurisdiction or '*'} {self.rate}"

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, rule: str, **params: Any) -> None:
            errors.setdefault(field, []).append(
                ValidationError(message, code=rule, params=params or None)
            )

        kind = self.item_type if self.item_type_id else None
        if kind is not None and (
            kind.category != PayItemCategory.EMPLOYER_CONTRIBUTION
            or kind.formula not in (Formula.EHT, Formula.WORKERS_COMP, Formula.RRSP_MATCH)
            or kind.organisation_id != self.organisation_id
        ):
            refuse(
                "item_type",
                _(
                    "Rates are for the organisation's employer health tax, workers' compensation "
                    "and RRSP match types."
                ),
                "payroll.employer_rate.item_type",
            )
        if self.rate is not None and not Decimal("0") <= self.rate <= Decimal("1"):
            refuse(
                "rate",
                _("Enter the rate as a fraction from 0 to 1 (0.0195 for 1.95 %)."),
                "payroll.employer_rate.rate",
            )
        if self.effective_from and self.effective_to and self.effective_to < self.effective_from:
            refuse(
                "effective_to",
                _("The rate can't end before it starts."),
                "payroll.employer_rate.dates",
            )
        if self.jurisdiction:
            from .jurisdictions import PROVINCES

            self.jurisdiction = self.jurisdiction.upper()
            if self.jurisdiction not in PROVINCES:
                refuse(
                    "jurisdiction",
                    _("Choose a province or territory (AB … YT), or leave it empty for all."),
                    "payroll.employer_rate.jurisdiction",
                )
        if not errors and kind is not None and self._overlaps():
            refuse(
                "effective_from",
                _(
                    "%(name)s already has a rate in force for %(where)s on some of these days. "
                    "End it first."
                ),
                "payroll.employer_rate.overlap",
                name=kind.name,
                where=self.jurisdiction or _("every province"),
            )
        if errors:
            raise EmployerContributionRateError(errors)

    def _overlaps(self) -> bool:
        others = EmployerContributionRate._base_manager.filter(
            item_type_id=self.item_type_id,
            jurisdiction=self.jurisdiction,
            deleted_at__isnull=True,
        )
        if self.pk:
            others = others.exclude(pk=self.pk)
        if self.effective_to is not None:
            others = others.filter(effective_from__lte=self.effective_to)
        return others.filter(
            models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=self.effective_from)
        ).exists()
