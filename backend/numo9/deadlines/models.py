"""The deadline read model (O-04-T02).

``Deadline`` — one statutory or practice deadline of an organisation:

- ``type`` — what is due (``DeadlineType``: the GST/HST and QST return and payment, the payroll
  remittance, the corporate instalment, balance due and T2 return, the T4 / T4A / T5 / RL-1
  slips, an engagement, or a custom entry);
- ``registration`` / ``registration_ref`` — the program account it is for (the RT, QST, RP or RC
  registration; ``registration_ref`` keeps its display number, ``-`` when there is none);
- ``period_start`` / ``period_end`` — the period the deadline is for (the filing period, the
  remitting period, the tax year…);
- ``nominal_due_date`` — the date the rule gives, ``due_date`` — that date rolled to a business
  day (``numo9.deadlines.calendar``), ``due_at`` — 23:59:59 of ``due_date`` in the organisation's
  time zone (an aware datetime: "overdue" is ``now > due_at``);
- ``status`` — upcoming / due soon / overdue / filed / paid (``numo9.deadlines.status``);
- ``source_type`` / ``source_ref`` — the source row (``tax.filingperiod`` and its public id…);
- ``natural_key`` — ``<org>:<type>:<registration>:<period>`` (public ids and the period start;
  ``numo9.deadlines.keys``) — **unique**: regenerating updates the row of the key, never adds a
  second one;
- ``derived`` — generated from a source (read-only: it changes at its source) or a **custom**
  entry (``type = custom``, ``derived = False``: the only kind people edit or delete).

Not row-level secured on purpose: the practice calendar reads the deadlines of every organisation
the person may access in **one** query (``organisation__in`` the A-01 resolver's set — 2,000
organisations' agenda in under a second, O-04 perf target), which forced RLS would turn into one
query per organisation. Every read goes through ``OrgScopedManager`` (one organisation) or the
practice API's resolver-filtered ``unscoped`` query; the practice and tenant sweeps cover the
routes.
"""

from __future__ import annotations

from typing import ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy

from numo9.tenancy.models import OrgOwnedModel, PracticeOwnedModel

MONEY_DIGITS = 18
MONEY_PLACES = 2


class DeadlineType(models.TextChoices):
    GST_HST_RETURN = "gst_hst_return", pgettext_lazy("deadline type", "GST/HST return")
    GST_HST_PAYMENT = "gst_hst_payment", pgettext_lazy("deadline type", "GST/HST payment")
    QST_RETURN = "qst_return", pgettext_lazy("deadline type", "QST return")
    QST_PAYMENT = "qst_payment", pgettext_lazy("deadline type", "QST payment")
    PAYROLL_REMITTANCE = "payroll_remittance", pgettext_lazy("deadline type", "Payroll remittance")
    CORP_INSTALMENT = "corp_instalment", pgettext_lazy("deadline type", "Corporate tax instalment")
    CORP_BALANCE_DUE = (
        "corp_balance_due",
        pgettext_lazy("deadline type", "Corporate tax balance due"),
    )
    T2 = "t2", pgettext_lazy("deadline type", "T2 corporation income tax return")
    T4 = "t4", pgettext_lazy("deadline type", "T4 slips and summary")
    T4A = "t4a", pgettext_lazy("deadline type", "T4A slips and summary")
    T5 = "t5", pgettext_lazy("deadline type", "T5 slips and summary")
    RL1 = "rl1", pgettext_lazy("deadline type", "RL-1 slips and summary")
    ENGAGEMENT = "engagement", pgettext_lazy("deadline type", "Engagement")
    CUSTOM = "custom", pgettext_lazy("deadline type", "Custom")


#: Types paid through G-09 tax payments ("Pay" action, ``paid`` status).
PAYMENT_TYPES: frozenset[str] = frozenset(
    {
        DeadlineType.GST_HST_PAYMENT,
        DeadlineType.QST_PAYMENT,
        DeadlineType.PAYROLL_REMITTANCE,
        DeadlineType.CORP_INSTALMENT,
        DeadlineType.CORP_BALANCE_DUE,
    }
)
#: Types that are a return or information return to file ("filed" status).
FILING_TYPES: frozenset[str] = frozenset(
    {
        DeadlineType.GST_HST_RETURN,
        DeadlineType.QST_RETURN,
        DeadlineType.T2,
        DeadlineType.T4,
        DeadlineType.T4A,
        DeadlineType.T5,
        DeadlineType.RL1,
    }
)


class DeadlineStatus(models.TextChoices):
    UPCOMING = "upcoming", pgettext_lazy("deadline status", "Upcoming")
    DUE_SOON = "due_soon", pgettext_lazy("deadline status", "Due soon")
    OVERDUE = "overdue", pgettext_lazy("deadline status", "Overdue")
    FILED = "filed", pgettext_lazy("deadline status", "Filed")
    PAID = "paid", pgettext_lazy("deadline status", "Paid")


#: Done: never overdue, never removed by a regeneration (history).
DONE_STATUSES: frozenset[str] = frozenset({DeadlineStatus.FILED, DeadlineStatus.PAID})


class Deadline(OrgOwnedModel):
    """One deadline of an organisation (module docstring)."""

    type = models.CharField(_("type"), max_length=20, choices=DeadlineType.choices)
    label = models.CharField(_("label"), max_length=200)
    registration = models.ForeignKey(
        "orgsettings.TaxRegistration",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="deadlines",
        verbose_name=_("registration"),
    )
    registration_ref = models.CharField(_("registration"), max_length=40, default="-")
    period_start = models.DateField(_("period start"), null=True, blank=True)
    period_end = models.DateField(_("period end"), null=True, blank=True)
    nominal_due_date = models.DateField(_("due date before the business-day roll"), null=True)
    due_date = models.DateField(_("due date"))
    due_at = models.DateTimeField(_("due at"))
    status = models.CharField(
        _("status"), max_length=10, choices=DeadlineStatus.choices, default=DeadlineStatus.UPCOMING
    )
    amount = models.DecimalField(
        _("amount"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, null=True, blank=True
    )
    source_type = models.CharField(_("source"), max_length=40, blank=True)
    source_ref = models.CharField(_("source reference"), max_length=60, blank=True)
    natural_key = models.CharField(_("natural key"), max_length=200)
    derived = models.BooleanField(_("derived from a source"), default=True)
    note = models.TextField(_("note"), max_length=2000, blank=True)
    details = models.JSONField(_("details"), default=dict, blank=True)
    filed_at = models.DateTimeField(_("filed at"), null=True, blank=True)
    paid_at = models.DateTimeField(_("paid at"), null=True, blank=True)
    generated_at = models.DateTimeField(_("generated at"), null=True, blank=True)

    class Meta:
        ordering = ("due_date", "type", "id")
        verbose_name = _("deadline")
        verbose_name_plural = _("deadlines")
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "due_date"), name="deadline_org_due_idx"),
            models.Index(fields=("due_date", "organisation"), name="deadline_due_org_idx"),
        ]
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=("natural_key",), name="deadline_natural_key_unique"),
            models.CheckConstraint(
                condition=models.Q(type__in=DeadlineType.values), name="deadline_type_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=DeadlineStatus.values), name="deadline_status_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(period_start__isnull=True)
                | models.Q(period_end__isnull=True)
                | models.Q(period_end__gte=models.F("period_start")),
                name="deadline_period_dates",
            ),
            # Custom entries are the only ones people write; every other type is derived.
            models.CheckConstraint(
                condition=models.Q(derived=False, type="custom")
                | (models.Q(derived=True) & ~models.Q(type="custom")),
                name="deadline_custom_not_derived",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.label} — {self.due_date:%Y-%m-%d}"

    @property
    def is_done(self) -> bool:
        return self.status in DONE_STATUSES

    @property
    def editable(self) -> bool:
        """Only custom entries are edited by people; derived ones change at their source."""
        return not self.derived

    def clean(self) -> None:
        if self.due_date is None:
            raise ValidationError(
                {"due_date": ValidationError(_("Give the due date."), code="deadlines.due_date")}
            )


# ---- business-day roll rules (O-04-T03) --------------------------------------------------------


class RollMethod(models.TextChoices):
    NEXT_BUSINESS_DAY = "next_business_day", _("Next business day")
    PREVIOUS_BUSINESS_DAY = "previous_business_day", _("Previous business day")
    NONE = "none", _("No roll")


class DeadlineRule(models.Model):
    """How a deadline type's date moves off a weekend or holiday (O-04-T03): platform data, the
    same for every organisation, one row per type (seeded by ``deadlines 0002``; the Platform
    Owner edits the rows, and the accountant confirms them — ``client_confirmed``).

    - ``roll`` — next business day (the CRA / Revenu Québec rule: a return or payment received
      then is on time; the default), previous business day, or none (practice dates);
    - ``jurisdictions`` — whose statutory holidays count (N-13 calendars, ``numo9.holidays``):
      ``FED`` for the CRA, ``FED`` + ``QC`` for Revenu Québec (QST, RL-1); ``ORG`` stands for the
      organisation's own province.
    """

    deadline_type = models.CharField(
        _("deadline type"), max_length=20, choices=DeadlineType.choices, unique=True
    )
    roll = models.CharField(
        _("roll"), max_length=24, choices=RollMethod.choices, default=RollMethod.NEXT_BUSINESS_DAY
    )
    jurisdictions = models.JSONField(_("holiday calendars"), default=list, blank=True)
    source = models.CharField(_("source"), max_length=300, blank=True)
    note = models.CharField(_("note"), max_length=500, blank=True)
    client_confirmed = models.BooleanField(_("confirmed by the client"), default=False)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ("deadline_type",)
        verbose_name = _("deadline rule")
        verbose_name_plural = _("deadline rules")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(roll__in=RollMethod.values), name="deadline_rule_roll_valid"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.deadline_type}: {self.roll}"


# ---- nightly regeneration runs (O-04-T10) ------------------------------------------------------


class RegenerationRun(models.Model):
    """One nightly full regeneration of every organisation's calendar (O-04-T10): when, how long
    (``seconds`` → the ``calendar_regen_seconds`` metric) and how many deadlines it changed. A
    platform record (counts only, no organisation's data)."""

    started_at = models.DateTimeField(_("started at"))
    finished_at = models.DateTimeField(_("finished at"), null=True, blank=True)
    seconds = models.FloatField(_("seconds"), default=0)
    organisations = models.PositiveIntegerField(_("organisations"), default=0)
    created = models.PositiveIntegerField(_("created"), default=0)
    updated = models.PositiveIntegerField(_("updated"), default=0)
    deleted = models.PositiveIntegerField(_("deleted"), default=0)
    errors = models.PositiveIntegerField(_("errors"), default=0)

    class Meta:
        ordering = ("-started_at",)
        verbose_name = _("calendar regeneration run")
        verbose_name_plural = _("calendar regeneration runs")

    def __str__(self) -> str:
        return f"{self.started_at:%Y-%m-%d %H:%M} ({self.changes} changes)"

    @property
    def changes(self) -> int:
        return self.created + self.updated + self.deleted


# ---- personal iCal feeds (O-04-T13, EXTRA E4) --------------------------------------------------


class CalendarFeed(PracticeOwnedModel):
    """A staff member's read-only iCal feed of their deadlines (O-04-T13): the token is shown
    once and only its SHA-256 is kept (``token_hash``); a feed is revoked (``revoked_at``) — the
    link answers 404 at once — and replaced by creating a new one. One live feed per member."""

    member = models.ForeignKey(
        "tenancy.PracticeMember",
        on_delete=models.CASCADE,
        related_name="calendar_feeds",
        verbose_name=_("staff member"),
    )
    token_hash = models.CharField(_("token fingerprint"), max_length=64, unique=True)
    hint = models.CharField(_("token hint"), max_length=8, blank=True)
    revoked_at = models.DateTimeField(_("revoked at"), null=True, blank=True)
    last_used_at = models.DateTimeField(_("last used at"), null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = _("calendar feed")
        verbose_name_plural = _("calendar feeds")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("member",),
                condition=models.Q(revoked_at__isnull=True),
                name="deadline_feed_one_live_per_member",
            ),
        ]

    def __str__(self) -> str:
        return f"iCal feed …{self.hint}"
