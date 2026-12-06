"""Record of Employment data (N-09-T02; blocks and codes documented in docs/payroll/roe.md).

Reference data (platform, the same for every organisation; seeded from
``data/roe_reference.json`` by ``seed.seed_reference``):

- ``ROEReasonCode`` — block 16 reasons (A00 shortage of work, E00 quit, M00 dismissal…), with
  whether an expected recall date is allowed (not for E, G, M) and whether block 18 must explain
  it (K00 "Other");
- ``ROEPayPeriodRule`` — per pay-period type (block 6: W, B, S, E, M, O, H) the number of most
  recent pay periods reported for insurable hours (15A), earnings by pay period (15C) and total
  insurable earnings (15B);
- ``ROEMoneyCode`` — the codes of blocks 17A (vacation pay), 17C (other monies) and 19 (special
  payments).

``ROE`` (organisation-owned, audited) — one Record of Employment of a worker: the blocks that are
the ROE's own data (2 amended serial, 1 serial once submitted, 3, 6, 10–14, 15A, 15B, 16, 18,
20–22); blocks 4, 5, 7, 8 and 9 (employer and employee identity) are read from the organisation
and worker records at export (N-09-T06), never copied. Children: ``ROEPayPeriodEarning`` (15C,
pay period 1 = the final pay period) and ``ROEPayment`` (17A / 17B / 17C / 19).

Status machine::

    draft ⇄ ready ──submit (serial)──▶ submitted ──(amending ROE submitted)──▶ amended

Illegal moves raise ``RoeError`` (``roe.transition``). The auto-fill from payroll history
(N-09-T03/T04), validation per block (T05), export (T06) and reminders (T07) build on these models.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any, ClassVar

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import translation
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

#: Calendar days after the end of the final pay period by which the ROE is due (ROE Web).
DUE_DAYS = 5
SERIAL_RE = re.compile(r"^[WM]\d{8}$")


class RoeError(ValidationError):
    """A refused ROE change: ``{field: [error]}`` with stable ``roe.…`` codes."""

    @classmethod
    def on(cls, field: str, message: Any, code: str) -> RoeError:
        return cls({field: ValidationError(message, code=code)})


class _Bilingual(models.Model):
    name_en = models.CharField(_("name (English)"), max_length=160)
    name_fr = models.CharField(_("name (French)"), max_length=160)
    sort = models.PositiveSmallIntegerField(_("order"), default=0)

    class Meta:
        abstract = True

    @property
    def name(self) -> str:
        """The name in the active language (French for fr-*, else English)."""
        language = translation.get_language() or "en"
        return self.name_fr if language.lower().startswith("fr") else self.name_en


# ---- reference data (platform) ----------------------------------------------------------------


class ROEReasonCode(_Bilingual):
    """A reason for issuing the ROE (block 16)."""

    code = models.CharField(_("code"), max_length=3, unique=True)
    group = models.CharField(_("letter group"), max_length=1)
    recall_allowed = models.BooleanField(
        _("expected recall allowed"),
        default=True,
        help_text=_("Block 14 'recall expected' is refused for quits, retirements, dismissals."),
    )
    needs_comment = models.BooleanField(
        _("needs a comment"), default=False, help_text=_("Block 18 must explain the reason.")
    )
    active = models.BooleanField(_("active"), default=True)
    note = models.CharField(_("note"), max_length=300, blank=True)

    class Meta:
        ordering = ("sort", "code")
        verbose_name = _("ROE reason code")
        verbose_name_plural = _("ROE reason codes")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(code__regex=r"^[A-Z][0-9]{2}$"), name="roe_reason_code_format"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} {self.name}"


class PayPeriodType(models.TextChoices):
    """Block 6 codes (ROE Web)."""

    WEEKLY = "W", _("Weekly")
    BI_WEEKLY = "B", _("Bi-weekly")
    SEMI_MONTHLY = "S", _("Semi-monthly")
    SEMI_MONTHLY_NON_STANDARD = "E", _("Semi-monthly, non-standard")
    MONTHLY = "M", _("Monthly")
    MONTHLY_NON_STANDARD = "O", _("Monthly, non-standard")
    THIRTEEN = "H", _("13 pay periods a year")


class ROEPayPeriodRule(_Bilingual):
    """How many most recent pay periods an ROE reports, per pay-period type."""

    code = models.CharField(
        _("pay period type"), max_length=1, choices=PayPeriodType.choices, unique=True
    )
    periods_per_year = models.PositiveSmallIntegerField(_("pay periods a year"))
    hours_periods = models.PositiveSmallIntegerField(_("pay periods for insurable hours (15A)"))
    earnings_periods = models.PositiveSmallIntegerField(
        _("pay periods of earnings by pay period (15C)")
    )
    total_earnings_periods = models.PositiveSmallIntegerField(
        _("pay periods for total insurable earnings (15B)")
    )

    class Meta:
        ordering = ("sort", "code")
        verbose_name = _("ROE pay-period rule")
        verbose_name_plural = _("ROE pay-period rules")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(
                    hours_periods__gte=1,
                    hours_periods__lte=53,
                    earnings_periods__gte=1,
                    earnings_periods__lte=53,
                    total_earnings_periods__gte=1,
                    total_earnings_periods__lte=53,
                ),
                name="roe_pay_period_rule_counts",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} {self.name}"


class PaymentBlock(models.TextChoices):
    VACATION = "17A", _("Vacation pay (17A)")
    STAT_HOLIDAY = "17B", _("Statutory holiday pay (17B)")
    OTHER_MONIES = "17C", _("Other monies (17C)")
    SPECIAL = "19", _("Special payments (19)")


#: Blocks whose payments carry a code from ``ROEMoneyCode``.
CODED_BLOCKS = frozenset({PaymentBlock.VACATION, PaymentBlock.OTHER_MONIES, PaymentBlock.SPECIAL})


class ROEMoneyCode(_Bilingual):
    """A code of block 17A, 17C or 19."""

    block = models.CharField(
        _("block"),
        max_length=3,
        choices=[(b.value, b.label) for b in PaymentBlock if b in CODED_BLOCKS],
    )
    code = models.CharField(_("code"), max_length=5)
    note = models.CharField(_("note"), max_length=300, blank=True)
    active = models.BooleanField(_("active"), default=True)

    class Meta:
        ordering = ("block", "sort", "code")
        verbose_name = _("ROE payment code")
        verbose_name_plural = _("ROE payment codes")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=("block", "code"), name="roe_money_code_unique"),
        ]

    def __str__(self) -> str:
        return f"{self.block} {self.code} {self.name}"


# ---- the ROE (organisation-owned) -------------------------------------------------------------


class ROEStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    READY = "ready", _("Ready to submit")
    SUBMITTED = "submitted", _("Submitted")
    AMENDED = "amended", _("Amended")


TRANSITIONS: dict[str, frozenset[str]] = {
    ROEStatus.DRAFT: frozenset({ROEStatus.READY}),
    ROEStatus.READY: frozenset({ROEStatus.DRAFT, ROEStatus.SUBMITTED}),
    ROEStatus.SUBMITTED: frozenset({ROEStatus.AMENDED}),
    ROEStatus.AMENDED: frozenset(),
}
#: Submitted and amended ROEs are filed with Service Canada: their blocks never change again.
FILED = frozenset({ROEStatus.SUBMITTED, ROEStatus.AMENDED})
FILED_MUTABLE = frozenset({"status", "updated_at"})


class RecallCode(models.TextChoices):
    """Block 14."""

    UNKNOWN = "U", _("Unknown")
    NOT_RETURNING = "N", _("Not returning")
    EXPECTED = "Y", _("Expected date of recall")


class Language(models.TextChoices):
    """Block 20."""

    ENGLISH = "E", _("English")
    FRENCH = "F", _("French")


class ROE(AuditedModel, OrgOwnedModel):
    """One Record of Employment of a worker (module docstring)."""

    audit_scrub_text = True

    worker = models.ForeignKey(
        "people.Worker",
        on_delete=models.PROTECT,
        related_name="roes",
        verbose_name=pgettext_lazy("people", "worker"),
    )
    status = models.CharField(
        _("status"), max_length=10, choices=ROEStatus.choices, default=ROEStatus.DRAFT
    )
    serial_number = models.CharField(
        _("serial number (block 1)"),
        max_length=9,
        blank=True,
        help_text=_("Given by ROE Web when the ROE is submitted, e.g. W12345678."),
    )
    amends = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="amendments",
        verbose_name=_("amends (block 2)"),
    )
    payroll_reference = models.CharField(
        _("employer's payroll reference (block 3)"), max_length=15, blank=True
    )
    pay_period_type = models.CharField(
        _("pay period type (block 6)"), max_length=1, choices=PayPeriodType.choices
    )
    first_day_worked = models.DateField(_("first day worked (block 10)"))
    last_day_paid = models.DateField(_("last day for which paid (block 11)"))
    final_pay_period_end = models.DateField(_("final pay period ending date (block 12)"))
    occupation = models.CharField(_("occupation (block 13)"), max_length=40, blank=True)
    recall_code = models.CharField(
        _("expected recall (block 14)"),
        max_length=1,
        choices=RecallCode.choices,
        default=RecallCode.UNKNOWN,
    )
    recall_date = models.DateField(_("expected date of recall"), null=True, blank=True)
    insurable_hours = models.DecimalField(
        _("total insurable hours (block 15A)"),
        max_digits=7,
        decimal_places=2,
        null=True,
        blank=True,
    )
    insurable_earnings = models.DecimalField(
        _("total insurable earnings (block 15B)"),
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    reason = models.ForeignKey(
        ROEReasonCode,
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=_("reason for issuing (block 16)"),
    )
    contact_name = models.CharField(_("contact person (block 16)"), max_length=60, blank=True)
    contact_phone = models.CharField(_("contact telephone (block 16)"), max_length=20, blank=True)
    comments = models.CharField(_("comments (block 18)"), max_length=500, blank=True)
    language = models.CharField(
        _("communication language (block 20)"),
        max_length=1,
        choices=Language.choices,
        default=Language.ENGLISH,
    )
    issuer_name = models.CharField(_("issuer (block 22)"), max_length=60, blank=True)
    issuer_phone = models.CharField(_("issuer telephone (block 21)"), max_length=20, blank=True)
    submitted_at = models.DateTimeField(_("submitted at"), null=True, blank=True)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("submitted by"),
    )

    class Meta:
        ordering = ("-final_pay_period_end", "-id")
        verbose_name = _("Record of Employment")
        verbose_name_plural = _("Records of Employment")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(status__in=ROEStatus.values), name="roe_status_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(pay_period_type__in=PayPeriodType.values),
                name="roe_pay_period_type_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(last_day_paid__gte=models.F("first_day_worked"))
                & models.Q(final_pay_period_end__gte=models.F("last_day_paid")),
                name="roe_dates_ordered",
            ),
            models.CheckConstraint(
                condition=(models.Q(recall_code="Y") & models.Q(recall_date__isnull=False))
                | (~models.Q(recall_code="Y") & models.Q(recall_date__isnull=True)),
                name="roe_recall_date_with_code_y",
            ),
            models.CheckConstraint(
                condition=models.Q(insurable_hours__isnull=True) | models.Q(insurable_hours__gte=0),
                name="roe_insurable_hours_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(insurable_earnings__isnull=True)
                | models.Q(insurable_earnings__gte=0),
                name="roe_insurable_earnings_positive",
            ),
            models.CheckConstraint(
                condition=~models.Q(status__in=["submitted", "amended"])
                | ~models.Q(serial_number=""),
                name="roe_filed_has_serial",
            ),
        ]

    def __str__(self) -> str:
        return self.serial_number or f"ROE {self.public_id}"

    @property
    def due_on(self) -> dt.date:
        """ROE Web: due 5 calendar days after the end of the final pay period."""
        return self.final_pay_period_end + dt.timedelta(days=DUE_DAYS)

    # ---- status machine ----------------------------------------------------------------------

    def transition(self, target: str) -> None:
        """Move to ``target`` (not saved); illegal moves raise ``roe.transition``."""
        if target not in TRANSITIONS.get(self.status, frozenset()):
            raise RoeError.on(
                "status",
                _("A Record of Employment can't go from %(current)s to %(target)s.")
                % {
                    "current": ROEStatus(self.status).label,
                    "target": ROEStatus(target).label if target in ROEStatus.values else target,
                },
                "roe.transition",
            )
        self.status = target

    # ---- guards ------------------------------------------------------------------------------

    def clean(self) -> None:
        if self.serial_number and not SERIAL_RE.match(self.serial_number):
            raise RoeError.on(
                "serial_number",
                _("An ROE serial number is W or M followed by 8 digits, e.g. W12345678."),
                "roe.serial",
            )
        if (
            self.recall_code == RecallCode.EXPECTED
            and self.reason_id is not None
            and not self.reason.recall_allowed
        ):
            raise RoeError.on(
                "recall_code",
                _(
                    "An expected date of recall can't be given with reason %(code)s (quit, "
                    "retirement or dismissal). Choose Unknown or Not returning."
                )
                % {"code": self.reason.code},
                "roe.recall_reason",
            )
        if self.amends_id is not None:
            if self.amends_id == self.pk:
                raise RoeError.on("amends", _("An ROE can't amend itself."), "roe.amends")
            amended = self.amends
            if amended is not None and amended.worker_id != self.worker_id:
                raise RoeError.on(
                    "amends",
                    _("An amended ROE must be for the same worker as the ROE it amends."),
                    "roe.amends",
                )

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.clean()
        if self._state.adding:
            if self.status != ROEStatus.DRAFT:
                raise RoeError.on(
                    "status", _("A new Record of Employment starts as a draft."), "roe.transition"
                )
        else:
            self._check_stored_change()
        super().save(*args, **kwargs)

    def _check_stored_change(self) -> None:
        stored = type(self)._base_manager.filter(pk=self.pk).first()
        if stored is None:
            return
        if stored.status != self.status and self.status not in TRANSITIONS.get(
            stored.status, frozenset()
        ):
            raise RoeError.on(
                "status",
                _("A Record of Employment can't go from %(current)s to %(target)s.")
                % {
                    "current": ROEStatus(stored.status).label,
                    "target": ROEStatus(self.status).label
                    if self.status in ROEStatus.values
                    else self.status,
                },
                "roe.transition",
            )
        if stored.status in FILED:
            changed = [
                f.attname
                for f in self._meta.concrete_fields
                if f.attname not in FILED_MUTABLE
                and getattr(stored, f.attname) != getattr(self, f.attname)
            ]
            if changed:
                raise RoeError.on(
                    changed[0],
                    _(
                        "A submitted Record of Employment can't be changed: issue an amended ROE "
                        "instead."
                    ),
                    "roe.filed",
                )


class ROEPayPeriodEarning(OrgOwnedModel):
    """Block 15C: insurable earnings of one pay period (1 = the final pay period)."""

    roe = models.ForeignKey(
        ROE, on_delete=models.CASCADE, related_name="pay_periods", verbose_name=_("ROE")
    )
    period_number = models.PositiveSmallIntegerField(_("pay period"))
    amount = models.DecimalField(_("insurable earnings"), max_digits=10, decimal_places=2)

    class Meta:
        ordering = ("roe", "period_number")
        verbose_name = _("ROE insurable earnings by pay period")
        verbose_name_plural = _("ROE insurable earnings by pay period")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=("roe", "period_number"), name="roe_pay_period_unique"),
            models.CheckConstraint(
                condition=models.Q(period_number__gte=1, period_number__lte=53),
                name="roe_pay_period_number_range",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gte=0), name="roe_pay_period_amount_positive"
            ),
        ]


class PaymentPeriod(models.TextChoices):
    """Block 19: the amount is per day or per week."""

    DAY = "day", _("Per day")
    WEEK = "week", _("Per week")


class ROEPayment(OrgOwnedModel):
    """Blocks 17A (vacation pay), 17B (statutory holiday pay), 17C (other monies), 19 (special
    payments): one line each."""

    roe = models.ForeignKey(
        ROE, on_delete=models.CASCADE, related_name="payments", verbose_name=_("ROE")
    )
    block = models.CharField(_("block"), max_length=3, choices=PaymentBlock.choices)
    code = models.CharField(_("code"), max_length=5, blank=True)
    start_date = models.DateField(
        _("date"), null=True, blank=True, help_text=_("Holiday date (17B), start date (17A, 19).")
    )
    end_date = models.DateField(_("end date"), null=True, blank=True)
    amount = models.DecimalField(_("amount"), max_digits=12, decimal_places=2)
    period = models.CharField(
        _("per"), max_length=4, choices=PaymentPeriod.choices, blank=True, default=""
    )

    class Meta:
        ordering = ("roe", "block", "start_date", "id")
        verbose_name = _("ROE payment")
        verbose_name_plural = _("ROE payments")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(block__in=PaymentBlock.values), name="roe_payment_block_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gte=0), name="roe_payment_amount_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(end_date__isnull=True)
                | models.Q(start_date__isnull=False, end_date__gte=models.F("start_date")),
                name="roe_payment_dates_ordered",
            ),
            models.CheckConstraint(
                condition=~models.Q(block="17B") | models.Q(start_date__isnull=False, code=""),
                name="roe_payment_holiday_has_date",
            ),
        ]

    def clean(self) -> None:
        if (
            self.block in CODED_BLOCKS
            and not ROEMoneyCode.objects.filter(block=self.block, code=self.code).exists()
        ):
            raise RoeError.on(
                "code",
                _("%(code)s isn't a block %(block)s code.")
                % {"code": self.code or "—", "block": self.block},
                "roe.payment_code",
            )
        if self.block == PaymentBlock.SPECIAL and not self.period:
            raise RoeError.on(
                "period",
                _("Say whether the special payment is per day or per week."),
                "roe.payment_period",
            )

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.clean()
        super().save(*args, **kwargs)


class ReminderMilestone(models.TextChoices):
    """N-09-T07: the ROE reminder milestones."""

    DUE = "due", _("ROE due")
    OVERDUE = "overdue", _("ROE overdue")


class ROEReminder(OrgOwnedModel):
    """One ROE reminder sent (N-09-T07): when a worker's earnings are interrupted (an ROE in
    draft or ready, or a termination without an ROE) and once the ROE is overdue. Unique per
    worker, interruption date and milestone, so the hourly job never sends one twice."""

    worker = models.ForeignKey(
        "people.Worker",
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=pgettext_lazy("people", "worker"),
    )
    roe = models.ForeignKey(
        ROE,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reminders",
        verbose_name=_("ROE"),
    )
    interruption_on = models.DateField(_("interruption of earnings"))
    due_on = models.DateField(_("due date"))
    milestone = models.CharField(_("milestone"), max_length=8, choices=ReminderMilestone.choices)
    sent_at = models.DateTimeField(_("sent at"), auto_now_add=True)
    recipients = models.PositiveSmallIntegerField(_("recipients"), default=0)

    class Meta:
        ordering = ("worker", "interruption_on", "milestone")
        verbose_name = _("ROE reminder")
        verbose_name_plural = _("ROE reminders")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("worker", "interruption_on", "milestone"), name="roe_reminder_once"
            ),
            models.CheckConstraint(
                condition=models.Q(milestone__in=ReminderMilestone.values),
                name="roe_reminder_milestone_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.worker_id} · {self.interruption_on} · {self.milestone}"
