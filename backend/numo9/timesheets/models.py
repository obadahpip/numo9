"""Timesheets (J-02): time people spend on projects, with timers, rates and approval.

``TimeEntry`` (J-02-T02) — one person's time on one project (and optionally one of its tasks) on
one day:

- ``user`` — whose time it is; ``project`` / ``task`` — the task belongs to the project;
- ``date`` — the day, in the person's own calendar (a timer's start, in its time zone);
- ``minutes`` — whole minutes, above zero and at most a day (1,440); empty only while the entry is
  a **running timer** (``timer_started_at`` set; one running timer per person in an organisation,
  database index);
- ``billable`` and ``notes``;
- ``rate`` — the billing rate per hour and ``cost_rate`` — what an hour costs, resolved when the
  entry is saved as a draft (J-02-T03: task → project → person) and kept from then on;
  ``rate_source`` says where the rate came from;
- ``status`` — Draft → Submitted → Approved (→ Billed, J-03), or Rejected (with the reason) which
  is edited and submitted again like a draft. An approved or billed entry's content can't change:
  an approver unapproves it first (J-02-T06);
- ``timer_started_at`` / ``timer_time_zone`` — a running timer's start and the person's time zone
  (the stopped entry's date); ``timer_reminded_at`` — when the 10-hour reminder was sent (once,
  J-02-T11);
- ``submitted_*`` / ``decided_*`` / ``rejection_reason`` — the approval trail.

``PersonRate`` (J-02-T03) — a person's default rates in the organisation: ``rate`` (what an hour of
their time is billed at when neither the task nor the project has a rate) and ``cost_rate`` (what an
hour costs the organisation — the project's "time at cost"). One per person (an employee link, M-01,
may later fill it).

Every rule on the values is also a database check.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, ClassVar

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.orgsettings.locks import LockGuardMixin
from numo9.tenancy.models import OrgOwnedModel

#: A day has 24 hours (the cap of an entry, and of a person's day — J-02-T05).
DAY_MINUTES = 24 * 60
RATE_DIGITS = 18
RATE_PLACES = 4


class TimesheetError(ValidationError):
    """A refused time entry change: ``{field: [error]}``, each error with a stable code
    (``timesheets.…``)."""

    @classmethod
    def on(cls, field: str, message: Any, code: str, params: Any = None) -> TimesheetError:
        return cls({field: ValidationError(message, code=code, params=params)})


class TimeEntryStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    SUBMITTED = "submitted", _("Submitted")
    APPROVED = "approved", _("Approved")
    REJECTED = "rejected", _("Rejected")
    BILLED = "billed", _("Billed")


#: Statuses whose entries the person still edits (a rejected entry goes back to draft).
EDITABLE_STATUSES = (TimeEntryStatus.DRAFT, TimeEntryStatus.REJECTED)
#: Approved time — recorded once: it counts as project time at cost (J-01 P&L).
RECORDED_STATUSES = (TimeEntryStatus.APPROVED, TimeEntryStatus.BILLED)


class RateSource(models.TextChoices):
    TASK = "task", _("Task rate")
    PROJECT = "project", _("Project rate")
    PERSON = "person", _("Person's rate")
    NONE = "none", _("No rate")


#: The fields that make an entry's content: they can't change once it is approved.
CONTENT_FIELDS = (
    "user_id",
    "project_id",
    "task_id",
    "date",
    "minutes",
    "billable",
    "notes",
    "rate",
    "cost_rate",
)


class TimeEntry(LockGuardMixin, AuditedModel, OrgOwnedModel):
    """A person's time on a project for one day (module docstring). The J-02-T05 rules
    (``numo9.timesheets.rules``: 24 h a day, lock dates, closed projects) run on every save."""

    # Lock dates (A-05): the general-ledger lock, on a change of the time (``lock_applies``).
    lock_module = "gl"
    lock_date_field = "date"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="time_entries",
        verbose_name=_("person"),
    )
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.PROTECT,
        related_name="time_entries",
        verbose_name=_("project"),
    )
    task = models.ForeignKey(
        "projects.ProjectTask",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="time_entries",
        verbose_name=_("task"),
    )
    date = models.DateField(_("date"))
    minutes = models.PositiveIntegerField(_("minutes"), null=True, blank=True)
    billable = models.BooleanField(_("billable"), default=True)
    notes = models.TextField(_("notes"), blank=True)
    rate = models.DecimalField(
        _("hourly rate"),
        max_digits=RATE_DIGITS,
        decimal_places=RATE_PLACES,
        null=True,
        blank=True,
    )
    cost_rate = models.DecimalField(
        _("hourly cost rate"),
        max_digits=RATE_DIGITS,
        decimal_places=RATE_PLACES,
        null=True,
        blank=True,
    )
    rate_source = models.CharField(
        _("rate from"), max_length=10, choices=RateSource.choices, default=RateSource.NONE
    )
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=TimeEntryStatus.choices,
        default=TimeEntryStatus.DRAFT,
    )
    timer_started_at = models.DateTimeField(_("timer started at"), null=True, blank=True)
    timer_time_zone = models.CharField(_("timer time zone"), max_length=64, blank=True)
    timer_reminded_at = models.DateTimeField(_("timer reminder sent at"), null=True, blank=True)
    submitted_at = models.DateTimeField(_("submitted at"), null=True, blank=True)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("submitted by"),
    )
    decided_at = models.DateTimeField(_("approved or rejected at"), null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("approved or rejected by"),
    )
    rejection_reason = models.TextField(_("rejection reason"), blank=True)

    class Meta:
        ordering = ("date", "id")
        verbose_name = _("time entry")
        verbose_name_plural = _("time entries")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(minutes__isnull=True) | models.Q(minutes__gt=0),
                name="timesheets_entry_minutes_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(minutes__isnull=True) | models.Q(minutes__lte=DAY_MINUTES),
                name="timesheets_entry_minutes_at_most_a_day",
            ),
            models.CheckConstraint(
                condition=models.Q(minutes__isnull=False)
                | models.Q(timer_started_at__isnull=False, status=TimeEntryStatus.DRAFT),
                name="timesheets_entry_minutes_or_running_timer",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=TimeEntryStatus.values),
                name="timesheets_entry_status_valid",
            ),
            models.CheckConstraint(
                condition=(models.Q(rate__isnull=True) | models.Q(rate__gte=0))
                & (models.Q(cost_rate__isnull=True) | models.Q(cost_rate__gte=0)),
                name="timesheets_entry_rates_not_negative",
            ),
            models.UniqueConstraint(
                fields=("organisation", "user"),
                condition=models.Q(timer_started_at__isnull=False, deleted_at__isnull=True),
                name="timesheets_entry_one_running_timer",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "user", "date"), name="timesheets_user_day_idx"),
            models.Index(
                fields=("organisation", "project", "date"),
                name="timesheets_project_day_idx",
            ),
            models.Index(fields=("organisation", "status"), name="timesheets_status_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.date} · {self.duration_text()}"

    def audit_label(self) -> str:
        project = self.project.code if self.project_id else ""
        return f"{project} · {self}".strip(" ·")

    @property
    def is_running(self) -> bool:
        return self.timer_started_at is not None

    @property
    def hours(self) -> Any:
        from decimal import Decimal

        return Decimal(self.minutes or 0) / Decimal(60)

    def duration_text(self) -> str:
        """``h:mm`` (``7:30``); ``—`` while the timer runs."""
        if self.minutes is None:
            return "—"
        return f"{self.minutes // 60}:{self.minutes % 60:02d}"

    def lock_applies(self, stored: dict[str, Any] | None) -> bool:
        """Creating, deleting or changing the time — not a status change alone."""
        if stored is None:
            return True
        if stored.get("deleted_at") != self.deleted_at:
            return True
        return any(stored.get(field) != getattr(self, field) for field in CONTENT_FIELDS)

    def _stored(self) -> dict[str, Any] | None:
        if self.pk is None:
            return None
        row: dict[str, Any] | None = (
            TimeEntry._base_manager.filter(pk=self.pk).values("status", *CONTENT_FIELDS).first()
        )
        return row

    def clean(self) -> None:
        from decimal import Decimal

        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str) -> None:
            errors.setdefault(field, []).append(ValidationError(message, code=code))

        stored = self._stored()
        if stored is not None and stored["status"] in RECORDED_STATUSES:
            changed = [f for f in CONTENT_FIELDS if stored[f] != getattr(self, f)]
            if changed:
                refuse(
                    "status",
                    _(
                        "This time is approved, so it can't be changed. Ask an approver to "
                        "unapprove it first."
                    ),
                    "timesheets.entry.approved_locked",
                )
        if self.minutes is None:
            if self.timer_started_at is None:
                refuse(
                    "minutes",
                    _("Enter the time, e.g. 1:30 or 1.5."),
                    "timesheets.entry.minutes_required",
                )
        elif self.minutes <= 0:
            refuse(
                "minutes",
                _("Enter a time above zero. To remove the time, delete the entry."),
                "timesheets.entry.minutes_positive",
            )
        elif self.minutes > DAY_MINUTES:
            refuse(
                "minutes",
                _("An entry can't be longer than a day (24:00)."),
                "timesheets.entry.minutes_day",
            )
        task = self.task if self.task_id is not None else None
        if (
            task is not None
            and self.project_id is not None
            and (task.project_id != self.project_id or task.deleted_at is not None)
        ):
            refuse(
                "task",
                _("Choose a task of %(project)s.") % {"project": self.project.code},
                "timesheets.entry.task_project",
            )
        for field in ("rate", "cost_rate"):
            value = getattr(self, field)
            if value is not None and Decimal(value) < 0:
                refuse(field, _("Enter a rate of zero or more."), "timesheets.entry.rate")
        if self.status not in TimeEntryStatus.values:
            refuse("status", _("Unknown status."), "timesheets.entry.status")
        if errors:
            raise TimesheetError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.project_id is not None and not self.organisation_id:
            self.organisation_id = self.project.organisation_id
        self.notes = (self.notes or "").strip()
        update_fields = kwargs.get("update_fields")
        if update_fields is None or set(update_fields) - {
            "updated_at",
            "deleted_at",
            "timer_reminded_at",
        }:
            self.clean()
        from django.db import transaction

        from .rules import check_entry

        with transaction.atomic():
            check_entry(self, self._stored())
            super().save(*args, **kwargs)


class PersonRate(AuditedModel, OrgOwnedModel):
    """A person's default billing and cost rates per hour (module docstring)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="time_rates",
        verbose_name=_("person"),
    )
    rate = models.DecimalField(
        _("hourly rate"),
        max_digits=RATE_DIGITS,
        decimal_places=RATE_PLACES,
        null=True,
        blank=True,
    )
    cost_rate = models.DecimalField(
        _("hourly cost rate"),
        max_digits=RATE_DIGITS,
        decimal_places=RATE_PLACES,
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ("organisation", "user")
        verbose_name = _("person's rate")
        verbose_name_plural = _("people's rates")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "user"),
                condition=models.Q(deleted_at__isnull=True),
                name="timesheets_personrate_one_per_person",
            ),
            models.CheckConstraint(
                condition=(models.Q(rate__isnull=True) | models.Q(rate__gte=0))
                & (models.Q(cost_rate__isnull=True) | models.Q(cost_rate__gte=0)),
                name="timesheets_personrate_not_negative",
            ),
        ]

    def __str__(self) -> str:
        return str(getattr(self.user, "name", "") or self.user_id)

    def audit_label(self) -> str:
        return str(self)

    def clean(self) -> None:
        from decimal import Decimal

        for field in ("rate", "cost_rate"):
            value = getattr(self, field)
            if value is not None and Decimal(value) < 0:
                raise TimesheetError.on(
                    field, _("Enter a rate of zero or more."), "timesheets.rate.negative"
                )

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.clean()
        super().save(*args, **kwargs)


# ---- billable items on invoices (J-03) ---------------------------------------------------------


class BillableKind(models.TextChoices):
    TIME = "time", _("Time")
    BILL_LINE = "bill_line", _("Bill expense")
    CLAIM_LINE = "claim_line", _("Expense claim expense")


#: The entry field of each kind (exactly one is set, database check).
ENTRY_FIELDS = {
    BillableKind.TIME: "time_entry",
    BillableKind.BILL_LINE: "bill_line",
    BillableKind.CLAIM_LINE: "claim_line",
}


class BillableLinkStatus(models.TextChoices):
    ACTIVE = "active", _("Billed")
    RELEASED = "released", _("Released")


class ReleaseReason(models.TextChoices):
    LINE_REMOVED = "line_removed", _("Line removed from the invoice")
    INVOICE_VOIDED = "invoice_voided", _("Invoice voided")
    INVOICE_DELETED = "invoice_deleted", _("Draft invoice deleted")
    CREDITED = "credited", _("Invoice credited in full")


class BillableLink(AuditedModel, OrgOwnedModel):
    """One billable entry on one invoice line (J-03-T02): approved billable **time**
    (``time_entry``) or a billable **expense** — a posted bill's line (``bill_line``) or an
    approved expense claim's line (``claim_line``), J-03-T03 — pulled into an invoice.

    - ``kind`` says which entry field is set (exactly one, database check);
    - ``invoice`` / ``invoice_line`` — where it is billed; the line's ``billable_key`` equals
      ``line_key``. The editors and revisions (D-03b) replace an invoice's lines on every save, so
      the link follows the key: re-linked to the new line, or released when no line has it;
    - ``revision`` — the invoice revision that carries it (empty while the invoice is a draft);
    - ``quantity`` (hours, or 1 for an expense), ``cost`` (time at its rate, an expense at cost)
      and ``amount`` (what it adds to the invoice: an expense's cost with ``markup_pct``) in
      ``currency``;
    - ``status`` — **active** (the entry is billed) or **released** (``released_at``,
      ``release_reason``; ``credit_note`` when a credit note released it) — kept for the history.

    **Each entry is billed at most once**: one *active* link per entry — partial unique indexes
    per entry field — so a second pull of the same entry fails at the database even if two
    requests race (J-03-T05 adds the row lock and the friendly refusal)."""

    kind = models.CharField(_("type"), max_length=12, choices=BillableKind.choices)
    time_entry = models.ForeignKey(
        TimeEntry,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="billable_links",
        verbose_name=_("time entry"),
    )
    bill_line = models.ForeignKey(
        "purchases.BillLine",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="billable_links",
        verbose_name=_("bill line"),
    )
    claim_line = models.ForeignKey(
        "purchases.ExpenseClaimLine",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="billable_links",
        verbose_name=_("expense claim line"),
    )
    invoice = models.ForeignKey(
        "sales.Invoice",
        on_delete=models.PROTECT,
        related_name="billable_links",
        verbose_name=_("invoice"),
    )
    invoice_line = models.ForeignKey(
        "sales.InvoiceLine",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="billable_links",
        verbose_name=_("invoice line"),
    )
    line_key = models.UUIDField(_("invoice line key"))
    revision = models.ForeignKey(
        "sales.InvoiceRevision",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("invoice revision"),
    )
    quantity = models.DecimalField(
        _("quantity"), max_digits=18, decimal_places=4, default=Decimal("1")
    )
    cost = models.DecimalField(_("cost"), max_digits=18, decimal_places=2, default=Decimal("0"))
    markup_pct = models.DecimalField(
        _("mark-up %"), max_digits=7, decimal_places=2, default=Decimal("0")
    )
    amount = models.DecimalField(
        _("amount billed"), max_digits=18, decimal_places=2, default=Decimal("0")
    )
    currency = models.CharField(_("currency"), max_length=3, default="CAD")
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=BillableLinkStatus.choices,
        default=BillableLinkStatus.ACTIVE,
    )
    released_at = models.DateTimeField(_("released at"), null=True, blank=True)
    release_reason = models.CharField(
        _("why released"), max_length=20, choices=ReleaseReason.choices, blank=True
    )
    credit_note = models.ForeignKey(
        "sales.CreditNote",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("released by credit note"),
    )

    class Meta:
        ordering = ("invoice", "pk")
        verbose_name = _("billable item link")
        verbose_name_plural = _("billable item links")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(kind__in=BillableKind.values),
                name="timesheets_billable_kind_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=BillableLinkStatus.values),
                name="timesheets_billable_status_valid",
            ),
            # Exactly the entry of its kind.
            models.CheckConstraint(
                condition=models.Q(
                    kind=BillableKind.TIME,
                    time_entry__isnull=False,
                    bill_line__isnull=True,
                    claim_line__isnull=True,
                )
                | models.Q(
                    kind=BillableKind.BILL_LINE,
                    time_entry__isnull=True,
                    bill_line__isnull=False,
                    claim_line__isnull=True,
                )
                | models.Q(
                    kind=BillableKind.CLAIM_LINE,
                    time_entry__isnull=True,
                    bill_line__isnull=True,
                    claim_line__isnull=False,
                ),
                name="timesheets_billable_one_entry",
            ),
            # A released link says when; an active one has no release.
            models.CheckConstraint(
                condition=models.Q(
                    status=BillableLinkStatus.ACTIVE, released_at__isnull=True, release_reason=""
                )
                | models.Q(status=BillableLinkStatus.RELEASED, released_at__isnull=False),
                name="timesheets_billable_release_iff_released",
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0, cost__gte=0, amount__gte=0)
                & models.Q(markup_pct__gte=0),
                name="timesheets_billable_amounts_valid",
            ),
            # Each entry is billed at most once: one active link per entry.
            models.UniqueConstraint(
                fields=("time_entry",),
                condition=models.Q(status=BillableLinkStatus.ACTIVE),
                name="timesheets_billable_time_once",
            ),
            models.UniqueConstraint(
                fields=("bill_line",),
                condition=models.Q(status=BillableLinkStatus.ACTIVE),
                name="timesheets_billable_bill_line_once",
            ),
            models.UniqueConstraint(
                fields=("claim_line",),
                condition=models.Q(status=BillableLinkStatus.ACTIVE),
                name="timesheets_billable_claim_line_once",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("invoice", "status"), name="timesheets_billlink_inv_idx"),
            models.Index(fields=("line_key",), name="timesheets_billlink_key_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} → {self.invoice}"

    def audit_label(self) -> str:
        return str(self)

    @property
    def entry(self) -> Any:
        """The billed entry (a time entry, a bill line or an expense claim line)."""
        return getattr(self, ENTRY_FIELDS[BillableKind(self.kind)])

    @property
    def is_active(self) -> bool:
        return self.status == BillableLinkStatus.ACTIVE
