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

``TaxPayment`` (G-09-T08) — one payment (or part payment) of an obligation: ``amount`` (CAD),
``route`` (provider / bank_file / assisted), ``provider_key`` and ``provider_ref`` (P-06),
``status`` (scheduled, awaiting_approval, initiated, submitted, confirmed, failed, cancelled,
needs_review), ``scheduled_for``, ``idempotency_key`` (unique — G-09-T12) and ``attempt_no``,
``confirmation_no``, ``failure_reason``, ``source_account`` (the F-01 bank account it leaves
from), ``payment_date``, the posted ``journal`` (one per payment) and the ``receipt`` document,
``initiated_by`` / ``approved_by`` (+ when), ``submitted_at`` / ``confirmed_at``, ``details``.
**One in-flight payment per obligation** — a database partial unique index on the obligation
while the status is scheduled, awaiting approval, initiated, submitted or needs review (a second
one raises ``IntegrityError``). Confirmed payments don't block a later part payment of what is
still owing (partial payments, G-09 business rules); the pay service refuses an obligation with
nothing left.

``TaxPaymentEvent`` (G-09-T09) — the payment's status history, **append-only** (a database
trigger refuses UPDATE and DELETE, like the H-04 stock movements): ``from_status`` → ``to_status``
(``from_status`` empty for the creation), ``source`` (person, provider, poller, webhook, system),
``actor`` (the person, when there is one), ``note`` and ``data`` (provider reference,
confirmation number, failure reason, journal…). Every transition writes one
(``numo9.taxpayments.states``).

``TaxPaymentReminder`` (G-09-T20) — a reminder sent for an obligation, once per milestone:
``milestone`` 3 (three business days before the due date) or 0 (on the due date), or ``-1`` (a
scheduled assisted payment's day), with the number of people notified.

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

import pgtrigger
from django.conf import settings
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


class PaymentRoute(models.TextChoices):
    PROVIDER = "provider", _("Payment provider")
    BANK_FILE = "bank_file", _("Bank bill-payment file")
    ASSISTED = "assisted", _("Paid on the CRA or Revenu Québec site")


class PaymentStatus(models.TextChoices):
    SCHEDULED = "scheduled", _("Scheduled")
    AWAITING_APPROVAL = "awaiting_approval", _("Awaiting approval")
    INITIATED = "initiated", _("Initiated")
    SUBMITTED = "submitted", _("Submitted")
    CONFIRMED = "confirmed", _("Confirmed")
    FAILED = "failed", _("Failed")
    CANCELLED = "cancelled", _("Cancelled")
    NEEDS_REVIEW = "needs_review", _("Needs review")


#: In flight: at most one per obligation (partial unique index).
IN_FLIGHT: tuple[str, ...] = (
    PaymentStatus.SCHEDULED,
    PaymentStatus.AWAITING_APPROVAL,
    PaymentStatus.INITIATED,
    PaymentStatus.SUBMITTED,
    PaymentStatus.NEEDS_REVIEW,
)
FINAL_STATUSES: frozenset[str] = frozenset(
    {PaymentStatus.CONFIRMED, PaymentStatus.FAILED, PaymentStatus.CANCELLED}
)


class TaxPayment(OrgOwnedModel):
    """One payment of a tax obligation (module docstring)."""

    obligation = models.ForeignKey(
        TaxObligation,
        on_delete=models.PROTECT,
        related_name="payments",
        verbose_name=_("obligation"),
    )
    amount = models.DecimalField(_("amount"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES)
    currency = models.CharField(_("currency"), max_length=3, default="CAD")
    route = models.CharField(_("route"), max_length=10, choices=PaymentRoute.choices)
    provider_key = models.CharField(_("provider"), max_length=40, blank=True)
    provider_ref = models.CharField(_("provider reference"), max_length=120, blank=True)
    status = models.CharField(
        _("status"), max_length=20, choices=PaymentStatus.choices, default=PaymentStatus.INITIATED
    )
    scheduled_for = models.DateField(_("scheduled for"), null=True, blank=True)
    idempotency_key = models.CharField(_("idempotency key"), max_length=200, unique=True)
    attempt_no = models.PositiveSmallIntegerField(_("attempt"), default=1)
    confirmation_no = models.CharField(_("confirmation number"), max_length=60, blank=True)
    failure_reason = models.CharField(_("failure reason"), max_length=300, blank=True)
    source_account = models.ForeignKey(
        "banking.BankAccount",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("paid from"),
    )
    payment_date = models.DateField(_("payment date"), null=True, blank=True)
    journal = models.OneToOneField(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("journal"),
    )
    receipt = models.ForeignKey(
        "files.Document",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("receipt"),
    )
    initiated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("initiated by"),
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("approved by"),
    )
    approved_at = models.DateTimeField(_("approved at"), null=True, blank=True)
    submitted_at = models.DateTimeField(_("submitted at"), null=True, blank=True)
    confirmed_at = models.DateTimeField(_("confirmed at"), null=True, blank=True)
    details = models.JSONField(_("details"), default=dict, blank=True)

    class Meta:
        ordering = ("-created_at", "-id")
        verbose_name = _("tax payment")
        verbose_name_plural = _("tax payments")
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("provider_key", "provider_ref"), name="taxpay_payment_ref_idx"),
        ]
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("obligation",),
                condition=models.Q(status__in=IN_FLIGHT, deleted_at__isnull=True),
                name="taxpay_one_in_flight_per_obligation",
                violation_error_code="taxpayments.payment.in_flight",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="taxpay_payment_amount_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(route__in=PaymentRoute.values),
                name="taxpay_payment_route_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=PaymentStatus.values),
                name="taxpay_payment_status_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(status="confirmed") | ~models.Q(confirmation_no=""),
                name="taxpay_payment_confirmed_has_number",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.obligation} · {self.amount:.2f} · {self.status}"

    @property
    def is_final(self) -> bool:
        return self.status in FINAL_STATUSES


class EventSource(models.TextChoices):
    PERSON = "person", _("Person")
    PROVIDER = "provider", _("Payment provider")
    POLLER = "poller", _("Status check")
    WEBHOOK = "webhook", _("Provider notification")
    SYSTEM = "system", _("Numo9")


class TaxPaymentEvent(OrgOwnedModel):
    """One status change of a tax payment, append-only (module docstring)."""

    payment = models.ForeignKey(
        TaxPayment, on_delete=models.PROTECT, related_name="events", verbose_name=_("payment")
    )
    from_status = models.CharField(_("from"), max_length=20, blank=True)
    to_status = models.CharField(_("to"), max_length=20)
    source = models.CharField(_("source"), max_length=10, choices=EventSource.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("actor"),
    )
    note = models.CharField(_("note"), max_length=300, blank=True)
    data = models.JSONField(_("data"), default=dict, blank=True)

    class Meta:
        ordering = ("created_at", "id")
        verbose_name = _("tax payment event")
        verbose_name_plural = _("tax payment events")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(source__in=EventSource.values),
                name="taxpay_event_source_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(to_status__in=PaymentStatus.values),
                name="taxpay_event_status_valid",
            ),
        ]
        triggers: ClassVar[list[Any]] = [
            # Append-only (G-09-T09): the history is never edited or deleted.
            pgtrigger.Protect(name="append_only", operation=pgtrigger.Update | pgtrigger.Delete),
        ]

    def __str__(self) -> str:
        return f"{self.from_status or '∅'} → {self.to_status}"


class TaxPaymentReminder(OrgOwnedModel):
    """A reminder sent for an obligation, once per milestone (module docstring)."""

    obligation = models.ForeignKey(
        TaxObligation,
        on_delete=models.CASCADE,
        related_name="reminders",
        verbose_name=_("obligation"),
    )
    milestone = models.SmallIntegerField(_("milestone"))
    recipients = models.PositiveSmallIntegerField(_("people notified"), default=0)

    class Meta:
        ordering = ("created_at", "id")
        verbose_name = _("tax payment reminder")
        verbose_name_plural = _("tax payment reminders")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("obligation", "milestone"), name="taxpay_reminder_once"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.obligation} · {self.milestone}"
