"""Tax payments (G-09). Organisation data. Rules: docs/specs/tax-payments-accounting-rules.md.

``TaxObligation`` (G-09-T03) — a **read model**: one tax amount owing for one registration and
period, rebuilt from its source by the obligation builders (``numo9.taxpayments.obligations``):

- ``kind`` — ``gst_hst`` (G-03 return line 113 C), ``qst`` (G-04 line 213),
  ``payroll_remittance`` (N-07 remittance), ``corp_instalment`` / ``corp_balance`` (G-08),
  ``prov_payroll`` (configured provincial payroll tax, e.g. Ontario EHT); ``agency`` — ``cra`` or
  ``rq``;
- ``registration`` (A-05 ``TaxRegistration``, when there is one) and ``program_account`` (its
  compact number — what the payment carries); ``period_start`` / ``period_end``, ``due_date``;
- ``amount_due`` (from the source), ``paid_elsewhere`` (paid outside tax payments, as the source
  reports it — N-07's manual record, G-08's manual instalments), ``amount_paid`` (confirmed tax
  payments only — **a refresh never changes it**), ``balance`` = due − paid elsewhere − paid
  (kept by ``save``);
- ``status`` — owing / partly_paid / paid / refund_expected (a negative net tax: never payable) /
  nothing_owing; ``return_filed`` (GST/HST, QST: the period's return is filed — the pre-flight
  warns otherwise); ``source_type`` / ``source_ref`` (the source's public id);
  ``natural_key`` — unique per organisation (``gst_hst:<period id>``, ``corp_instalment:<year>:
  <due date>``…), so a rebuild updates the same row; ``details`` (the components: CPP, EI,
  income tax…; flags such as ``stale``), ``refreshed_at``.

``ProvincialPayrollTax`` (G-09-T06) — a provincial payroll tax the organisation pays (only when
it turns one on; e.g. Ontario's Employer Health Tax): ``jurisdiction``, ``name``,
``account_number`` (the provincial account the payment carries), ``item_codes`` (the N-03
employer-contribution item codes the tax is calculated in, ``["eht"]`` by default), the annual
due date (``due_month`` / ``due_day`` of the next year — 15 March for the Ontario EHT annual
return) and ``active``. Audited (A-04).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

ZERO = Decimal("0.00")
MONEY_DIGITS = 18
MONEY_PLACES = 2


class TaxPaymentError(ValidationError):
    """A refused tax-payment action: ``{field: [error]}`` with stable ``taxpayments.…`` codes."""

    @classmethod
    def on(cls, field: str, message: Any, code: str, **params: Any) -> TaxPaymentError:
        return cls({field: [ValidationError(message, code=code, params=params or None)]})


class ObligationKind(models.TextChoices):
    GST_HST = "gst_hst", _("GST/HST")
    QST = "qst", _("QST")
    PAYROLL_REMITTANCE = "payroll_remittance", _("Payroll source deductions")
    CORP_INSTALMENT = "corp_instalment", _("Corporate tax instalment")
    CORP_BALANCE = "corp_balance", _("Corporate tax balance due")
    PROV_PAYROLL = "prov_payroll", _("Provincial payroll tax")


class Agency(models.TextChoices):
    CRA = "cra", _("Canada Revenue Agency")
    RQ = "rq", _("Revenu Québec")


class ObligationStatus(models.TextChoices):
    OWING = "owing", _("Owing")
    PARTLY_PAID = "partly_paid", _("Partly paid")
    PAID = "paid", _("Paid")
    REFUND_EXPECTED = "refund_expected", _("Refund expected")
    NOTHING_OWING = "nothing_owing", _("Nothing owing")


def obligation_status(amount_due: Decimal, settled: Decimal) -> str:
    """The status of an amount due and what was paid against it (inside and outside Numo9)."""
    if amount_due < ZERO:
        return ObligationStatus.REFUND_EXPECTED
    if amount_due == ZERO:
        return ObligationStatus.NOTHING_OWING
    if settled >= amount_due:
        return ObligationStatus.PAID
    return ObligationStatus.PARTLY_PAID if settled > ZERO else ObligationStatus.OWING


class TaxObligation(OrgOwnedModel):
    """One tax amount owing for a registration and period (module docstring)."""

    kind = models.CharField(_("type"), max_length=20, choices=ObligationKind.choices)
    agency = models.CharField(_("agency"), max_length=3, choices=Agency.choices)
    registration = models.ForeignKey(
        "orgsettings.TaxRegistration",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="tax_obligations",
        verbose_name=_("registration"),
    )
    program_account = models.CharField(_("program account"), max_length=20, blank=True)
    label = models.CharField(_("label"), max_length=200)
    period_start = models.DateField(_("period start"), null=True, blank=True)
    period_end = models.DateField(_("period end"), null=True, blank=True)
    due_date = models.DateField(_("due date"))
    amount_due = models.DecimalField(
        _("amount due"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES
    )
    paid_elsewhere = models.DecimalField(
        _("paid outside tax payments"),
        default=ZERO,
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
    )
    amount_paid = models.DecimalField(
        _("paid through tax payments"),
        default=ZERO,
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
    )
    balance = models.DecimalField(
        _("balance"), default=ZERO, max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES
    )
    status = models.CharField(
        _("status"),
        max_length=16,
        choices=ObligationStatus.choices,
        default=ObligationStatus.OWING,
    )
    return_filed = models.BooleanField(_("return filed"), default=True)
    source_type = models.CharField(_("source"), max_length=40)
    source_ref = models.CharField(_("source reference"), max_length=60, blank=True)
    natural_key = models.CharField(_("natural key"), max_length=120)
    details = models.JSONField(_("details"), default=dict, blank=True)
    refreshed_at = models.DateTimeField(_("refreshed at"), null=True, blank=True)

    class Meta:
        ordering = ("due_date", "kind", "id")
        verbose_name = _("tax obligation")
        verbose_name_plural = _("tax obligations")
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "status", "due_date"), name="taxpay_obl_due_idx"),
        ]
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "natural_key"), name="taxpay_obligation_natural_key"
            ),
            models.CheckConstraint(
                condition=models.Q(kind__in=ObligationKind.values), name="taxpay_obl_kind_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(agency__in=Agency.values), name="taxpay_obl_agency_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=ObligationStatus.values),
                name="taxpay_obl_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(amount_paid__gte=0) & models.Q(paid_elsewhere__gte=0),
                name="taxpay_obl_paid_positive",
            ),
        ]

    def __str__(self) -> str:
        return self.label

    @property
    def settled(self) -> Decimal:
        return Decimal(self.paid_elsewhere) + Decimal(self.amount_paid)

    def recompute(self) -> None:
        """Balance and status from the amounts (``save`` calls it)."""
        due = Decimal(self.amount_due)
        self.balance = (due - self.settled) if due > ZERO else due
        self.status = obligation_status(due, self.settled)

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.recompute()
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            kwargs["update_fields"] = list({*update_fields, "balance", "status"})
        super().save(*args, **kwargs)


def default_item_codes() -> list[str]:
    return ["eht"]


class ProvincialPayrollTax(AuditedModel, OrgOwnedModel):
    """A provincial payroll tax the organisation pays (module docstring)."""

    jurisdiction = models.CharField(_("province"), max_length=2)
    name = models.CharField(_("name"), max_length=100)
    account_number = models.CharField(_("account number"), max_length=30, blank=True)
    item_codes = models.JSONField(_("pay item codes"), default=default_item_codes)
    due_month = models.PositiveSmallIntegerField(_("due month (next year)"), default=3)
    due_day = models.PositiveSmallIntegerField(_("due day"), default=15)
    active = models.BooleanField(_("active"), default=True)

    class Meta:
        ordering = ("jurisdiction", "name")
        verbose_name = _("provincial payroll tax")
        verbose_name_plural = _("provincial payroll taxes")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "jurisdiction", "name"),
                condition=models.Q(deleted_at__isnull=True),
                name="taxpay_provpayroll_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(due_month__gte=1, due_month__lte=12)
                & models.Q(due_day__gte=1, due_day__lte=31),
                name="taxpay_provpayroll_due_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.jurisdiction})"
