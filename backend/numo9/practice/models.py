"""Practice management models (Phase 4, component O).

Every table here is a practice's own record (``PracticeOwnedModel``, O-01-T02): it belongs to one
practice, is read through the practice API (``/api/v1/practice/…``) and is never part of an
organisation's books, even when it names an organisation the practice serves.

- ``PracticeSettings`` (O-01-T02) — one row per practice: its **billing organisation**, the
  organisation whose books are the practice's own (the practice keeps its books in Numo9 as an
  organisation it serves). Services take their sales tax codes from it (O-01-T05) and engagements
  are invoiced in it (O-02-T10). Empty until the practice sets it up.
- ``ServiceCategory`` / ``Service`` (O-01-T03) — the services the practice sells to the
  organisations it serves: name, code, description, category, billing type (one-off, monthly,
  quarterly, annual, per unit with its unit label), default sales tax code (a code *key* of the
  billing organisation's tax table, ``sales.ON.standard`` — its version is resolved on the
  document date, G-01), portal-visible flag, deliverables checklist (``deliverables.py``) and
  ``archived_at`` (archived services can't be bought but stay on historical engagements). Prices
  are separate, effective-dated rows (``ServicePrice``, O-01-T04).
- ``ServicePrice`` (O-01-T04) — one dated price of a service: amount (``numeric(18,2)``,
  ≥ 0.00), currency (CAD), ``effective_from`` … ``effective_to`` (inclusive, null = open). The
  prices of a service never overlap: a btree_gist exclusion constraint refuses it in the database
  (``practice_price_no_overlap``). A price change is a new row from a date — past rows are never
  rewritten, so engagements keep the price they were made at.
- ``Engagement`` / ``EngagementLine`` (O-02-T02) — the practice's engagement with one organisation
  it serves for one or more services: number (``ENG-0001``, per practice), status (the O-02 state
  machine, ``engagements.py``), period, owner (a practice member), due date, cancellation reason,
  recurrence (``recurs`` + the idempotency key ``org:service:period`` of the engagement generated
  for one period, O-02-T09). A line snapshots the service as it was sold: name, billing type, unit,
  tax code key, quantity and the unit price **on the engagement date** (``price_on``), or an
  override with its reason — later price changes never touch it.
- ``EngagementTransition`` (O-02-T03) — append-only (a database trigger refuses UPDATE and
  DELETE): one row per status change with from / to, the actor, the reason and how it happened
  (``via``: by hand, the signature flow, billing, the generator); the engagement's activity.
- ``EngagementLetterTemplate`` (O-02-T04) — the practice's engagement letter, English and French
  bodies with ``{placeholder}`` fields (``letters.py``), versioned: a change is a new version, a
  letter keeps the version it was made from.
- ``EngagementLetter`` (O-02-T05 … T07) — one issued version of an engagement's letter: its text,
  PDF (an A-06 document of the client organisation) and SHA-256, its status (sent → signed, or
  withdrawn when re-issued) and, once signed, the evidence of the in-house click-to-sign
  (``esign.py``): signer, time, IP, browser, consent text and the certificate PDF. A signed letter
  never changes (``save`` refuses it); a new version needs a new signature.
- ``EngagementView`` (O-02-T13) — one person's saved filters of the engagements list (personal:
  nobody else lists or opens it), stored on the server so it follows them to any browser.
- ``DocumentRequestTemplate`` / ``DocumentRequestTemplateItem`` (O-03-T02) — the practice's
  checklists of documents to ask a client for: a name, and items with an English and a French
  label, required / optional and a due offset (days after the request is made). Four originals are
  seeded per practice (``requests.seed_templates``, O-03-T04).
- ``DocumentRequest`` (O-03-T02) — one checklist sent to one organisation the practice serves:
  number (``REQ-0001``, per practice), title, message, optional engagement (O-02) and template, the
  tax year and period (``YYYY-MM``) its uploads are tagged with, status (draft → sent → completed,
  or cancelled with a reason), due date, and the ``source_key`` of a request made automatically
  (one per engagement, O-03-T12).
- ``DocumentRequestItem`` (O-03-T02) — one line of a request: label (EN / FR), required, own due
  date, status pending → uploaded → accepted / rejected, or ``na`` (not applicable) with its
  reason; the reviewer's comment, who reviewed and when.
- ``DocumentRequestUpload`` (O-03-T03) — the item ↔ A-06 ``Document`` link (the items'
  ``documents`` many-to-many): who uploaded it, its version on the item (1, 2… — replacing a file
  keeps the earlier one, ``replaced_at``) and whether it was a duplicate of a file the
  organisation already had (SHA-256). The document lives in the requested organisation's inbox,
  tagged with the request's period and tax year (``docrequests.link_document``).
- ``DocumentRequestReminder`` (O-03-T08) — one reminder step sent for a request (``before_10``,
  ``before_5``, ``before_2``, ``after_2``, ``after_5``, ``after_10`` days around its due date): the
  idempotency record of the daily reminder job — one row per request, step and due date (a new due
  date starts a new cycle), so a step is never sent twice.
- ``PracticeTask`` (O-06-T02) — a staff task of the practice, optionally for one organisation it
  serves: title, description, status (to do → doing → waiting on client → done, ``completed_at``
  set exactly when done — DB check), assignee (a practice member who may access the
  organisation, ``task_service``), due date, priority, a checklist (``validate_checklist``: at
  most 50 ``{"label", "done"}``) and its source — ``manual``, or the engagement deliverable,
  deadline or document request it was generated from (``source_type`` + ``source_id``, unique per
  practice: generators are idempotent, O-06-T04) with the source's label at the time
  (``source_label``, kept when the source is deleted); ``needs_reassignment`` (O-06-T06) — set
  when the assignee loses access to the organisation (the assignee is cleared).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, ClassVar

import pgtrigger
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import RangeOperators
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tax.models import DateRange
from numo9.tenancy.models import Organisation, PracticeAssignment, PracticeOwnedModel

from .deliverables import validate_deliverables

CAD = "CAD"
#: At most this many days ahead a deadline makes its task (O-06-T04).
TASK_LEAD_DAYS_MAX = 90


class PracticeSettings(AuditedModel, PracticeOwnedModel):
    billing_organisation = models.ForeignKey(
        Organisation,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("billing organisation"),
        help_text=_(
            "The organisation whose books are the practice's own: services take their tax codes "
            "from it and engagements are invoiced in it."
        ),
    )

    # Task generators (O-06-T04): which sources make staff tasks, and how many days before a
    # deadline its task appears (the "task noise" risk of the O-06 card: toggles + lead time).
    tasks_from_engagements = models.BooleanField(
        _("make tasks from engagement deliverables"), default=True, db_default=True
    )
    tasks_from_deadlines = models.BooleanField(
        _("make tasks from deadlines"), default=True, db_default=True
    )
    tasks_from_requests = models.BooleanField(
        _("make tasks to review uploaded documents"), default=True, db_default=True
    )
    task_deadline_lead_days = models.PositiveSmallIntegerField(
        _("days before a deadline its task appears"), default=14, db_default=14
    )
    # Auto-complete rule (O-06-T05): a source done (deadline filed / paid, engagement completed,
    # uploads reviewed) completes the tasks generated from it.
    tasks_autocomplete = models.BooleanField(
        _("complete tasks when their source is done"), default=True, db_default=True
    )

    class Meta:
        verbose_name = _("practice settings")
        verbose_name_plural = _("practice settings")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=["practice"], name="practice_settings_one_per_practice"),
            models.CheckConstraint(
                condition=models.Q(task_deadline_lead_days__lte=TASK_LEAD_DAYS_MAX),
                name="practice_settings_task_lead_days",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.practice} settings"

    def clean(self) -> None:
        if self.billing_organisation_id is None:
            return
        served = PracticeAssignment.objects.filter(
            practice_id=self.practice_id,
            organisation_id=self.billing_organisation_id,
            active=True,
        ).exists()
        if not served:
            raise ValidationError(
                {
                    "billing_organisation": ValidationError(
                        _("Choose an organisation this practice serves."),
                        code="practice.settings.billing_not_served",
                    )
                }
            )


# ---- service catalogue (O-01-T03) --------------------------------------------------------------


class BillingType(models.TextChoices):
    ONE_OFF = "one_off", _("One-off")
    MONTHLY = "monthly", _("Monthly")
    QUARTERLY = "quarterly", _("Quarterly")
    ANNUAL = "annual", _("Annual")
    PER_UNIT = "per_unit", _("Per unit")


#: Billing types that recur on a calendar period (O-02-T09 creates one engagement per period).
RECURRING_BILLING = frozenset({BillingType.MONTHLY, BillingType.QUARTERLY, BillingType.ANNUAL})

_ALIVE = models.Q(deleted_at__isnull=True)


class ServiceCategory(AuditedModel, PracticeOwnedModel):
    """A practice's own grouping of services (Bookkeeping, Tax filings, Year-end…)."""

    name = models.CharField(_("name"), max_length=80)
    sort = models.PositiveSmallIntegerField(_("order"), default=0)

    class Meta:
        ordering = ("sort", "name")
        verbose_name = _("service category")
        verbose_name_plural = _("service categories")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "practice",
                Lower("name"),
                condition=_ALIVE,
                name="practice_category_name_unique",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class Service(AuditedModel, PracticeOwnedModel):
    name = models.CharField(_("name"), max_length=120)
    code = models.CharField(
        _("code"), max_length=20, help_text=_("Short reference, unique in the practice: SVC-001.")
    )
    description = models.TextField(_("description"), max_length=1000, blank=True)
    category = models.ForeignKey(
        ServiceCategory,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="services",
        verbose_name=_("category"),
    )
    billing_type = models.CharField(
        _("billing"), max_length=12, choices=BillingType.choices, default=BillingType.ONE_OFF
    )
    unit_label = models.CharField(
        _("unit"),
        max_length=40,
        blank=True,
        help_text=_("What one unit is when billed per unit: employee, slip, hour."),
    )
    default_tax_code = models.CharField(
        _("tax code"),
        max_length=60,
        help_text=_("A sales tax code of the practice's billing organisation: sales.ON.standard."),
    )
    portal_visible = models.BooleanField(
        _("clients can buy it in the portal"), default=False, db_default=False
    )
    deliverables = models.JSONField(_("deliverables checklist"), default=list, blank=True)
    #: The starter-set entry this service was created from (O-01-T09): re-seeding skips it.
    seed_key = models.CharField(_("starter service"), max_length=40, blank=True, editable=False)
    archived_at = models.DateTimeField(_("archived at"), null=True, blank=True)
    #: The document request template sent to the client when an engagement of this service
    #: becomes engaged (O-03-T12).
    request_template = models.ForeignKey(
        "practice.DocumentRequestTemplate",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="services",
        verbose_name=_("document request template"),
        help_text=_("Sent to the client automatically when an engagement of this service starts."),
    )

    class Meta:
        ordering = ("name",)
        verbose_name = _("service")
        verbose_name_plural = _("services")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "practice", Lower("code"), condition=_ALIVE, name="practice_service_code_unique"
            ),
            models.UniqueConstraint(
                fields=["practice", "seed_key"],
                condition=_ALIVE & ~models.Q(seed_key=""),
                name="practice_service_seed_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(billing_type__in=BillingType.values),
                name="practice_service_billing_valid",
            ),
            # Per-unit billing names its unit; other billing types have none.
            models.CheckConstraint(
                condition=(models.Q(billing_type=BillingType.PER_UNIT) & ~models.Q(unit_label=""))
                | (~models.Q(billing_type=BillingType.PER_UNIT) & models.Q(unit_label="")),
                name="practice_service_unit_label",
            ),
            models.CheckConstraint(
                condition=models.Q(default_tax_code__startswith="sales."),
                name="practice_service_sales_tax_code",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["practice", "archived_at"], name="practice_service_live_idx"),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def is_archived(self) -> bool:
        return self.archived_at is not None

    @property
    def is_recurring(self) -> bool:
        return self.billing_type in RECURRING_BILLING

    def clean(self) -> None:
        errors: dict[str, ValidationError] = {}
        self.name = " ".join((self.name or "").split())
        self.code = (self.code or "").strip().upper()
        if not self.name:
            errors["name"] = ValidationError(
                _("Give the service a name."), code="practice.service.name_required"
            )
        if not self.code:
            errors["code"] = ValidationError(
                _("Give the service a code."), code="practice.service.code_required"
            )
        if self.billing_type == BillingType.PER_UNIT:
            self.unit_label = " ".join((self.unit_label or "").split())
            if not self.unit_label:
                errors["unit_label"] = ValidationError(
                    _("Say what one unit is (employee, slip, hour…)."),
                    code="practice.service.unit_required",
                )
        else:
            self.unit_label = ""
        try:
            self.deliverables = validate_deliverables(self.deliverables)
        except ValidationError as error:
            errors["deliverables"] = error
        if errors:
            raise ValidationError(errors)


class ServicePrice(AuditedModel, PracticeOwnedModel):
    service = models.ForeignKey(
        Service, on_delete=models.PROTECT, related_name="prices", verbose_name=_("service")
    )
    amount = models.DecimalField(_("price"), max_digits=18, decimal_places=2)
    currency = models.CharField(_("currency"), max_length=3, default=CAD, db_default=CAD)
    effective_from = models.DateField(_("effective from"))
    effective_to = models.DateField(_("effective to"), null=True, blank=True)

    class Meta:
        ordering = ("service", "effective_from")
        verbose_name = _("service price")
        verbose_name_plural = _("service prices")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(amount__gte=0), name="practice_price_not_negative"
            ),
            models.CheckConstraint(condition=models.Q(currency=CAD), name="practice_price_cad"),
            models.CheckConstraint(
                condition=models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=models.F("effective_from")),
                name="practice_price_range_valid",
            ),
            # PostgreSQL only (btree_gist): PostgresOnlyAddConstraint in the migration.
            ExclusionConstraint(
                name="practice_price_no_overlap",
                index_type="GIST",
                expressions=[
                    ("service", RangeOperators.EQUAL),
                    (
                        DateRange("effective_from", "effective_to", models.Value("[]")),
                        RangeOperators.OVERLAPS,
                    ),
                ],
                condition=models.Q(deleted_at__isnull=True),
                violation_error_code="practice.price.overlap",
                violation_error_message=_(
                    "Another price of this service is already in force on some of these days."
                ),
            ),
        ]

    def __str__(self) -> str:
        end = self.effective_to.isoformat() if self.effective_to else "…"
        return f"{self.service} {self.amount} {self.currency} {self.effective_from} – {end}"

    def audit_label(self) -> str:
        return f"{self.service} — {self.effective_from}"

    def covers(self, day: object) -> bool:
        return self.effective_from <= day and (  # type: ignore[operator]
            self.effective_to is None or day <= self.effective_to  # type: ignore[operator]
        )


# ---- engagements (O-02-T02) --------------------------------------------------------------------


class EngagementStatus(models.TextChoices):
    PROPOSED = "proposed", _("Proposed")
    AWAITING_SIGNATURE = "awaiting_signature", _("Awaiting signature")
    ENGAGED = "engaged", _("Engaged")
    IN_PROGRESS = "in_progress", _("In progress")
    IN_REVIEW = "in_review", _("In review")
    COMPLETED = "completed", _("Completed")
    BILLED = "billed", _("Billed")
    CANCELLED = "cancelled", _("Cancelled")


class Engagement(AuditedModel, PracticeOwnedModel):
    number = models.CharField(_("number"), max_length=20)
    title = models.CharField(_("title"), max_length=200)
    organisation = models.ForeignKey(
        Organisation,
        on_delete=models.PROTECT,
        related_name="practice_engagements",
        verbose_name=_("organisation"),
    )
    status = models.CharField(
        _("status"),
        max_length=20,
        choices=EngagementStatus.choices,
        default=EngagementStatus.PROPOSED,
    )
    engagement_date = models.DateField(
        _("engagement date"), help_text=_("The day the lines' prices are taken from.")
    )
    period_start = models.DateField(_("period start"), null=True, blank=True)
    period_end = models.DateField(_("period end"), null=True, blank=True)
    owner_staff = models.ForeignKey(
        "tenancy.PracticeMember",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("owner"),
    )
    due_date = models.DateField(_("due date"), null=True, blank=True)
    notes = models.TextField(_("notes"), max_length=2000, blank=True)
    cancelled_reason = models.TextField(_("cancellation reason"), max_length=1000, blank=True)
    #: A standing engagement of a recurring service: the generator (O-02-T09) makes one engagement
    #: per period from it.
    recurs = models.BooleanField(_("recurs every period"), default=False, db_default=False)
    recurring_parent = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="occurrences",
        verbose_name=_("generated from"),
    )
    #: ``<org>:<service>:<period start>`` of a generated engagement — one per period (O-02-T09).
    recurrence_key = models.CharField(
        _("recurrence key"), max_length=120, blank=True, editable=False
    )
    # Billing (O-02-T10): the invoice made in the practice's billing organisation — once.
    invoice_id = models.UUIDField(_("invoice"), null=True, blank=True, editable=False)
    invoice_number = models.CharField(
        _("invoice number"), max_length=40, blank=True, default="", db_default=""
    )
    billed_at = models.DateTimeField(_("billed at"), null=True, blank=True)

    class Meta:
        ordering = ("-engagement_date", "-number")
        verbose_name = _("engagement")
        verbose_name_plural = _("engagements")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["practice", "number"], name="practice_engagement_number_unique"
            ),
            models.UniqueConstraint(
                fields=["practice", "recurrence_key"],
                condition=~models.Q(recurrence_key=""),
                name="practice_engagement_one_per_period",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=EngagementStatus.values),
                name="practice_engagement_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(period_end__isnull=True)
                | models.Q(period_start__isnull=True)
                | models.Q(period_end__gte=models.F("period_start")),
                name="practice_engagement_period_valid",
            ),
            # A cancelled engagement says why.
            models.CheckConstraint(
                condition=~models.Q(status=EngagementStatus.CANCELLED)
                | ~models.Q(cancelled_reason=""),
                name="practice_engagement_cancel_reason",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["practice", "status"], name="practice_engagement_status_idx"),
            models.Index(fields=["organisation"], name="practice_engagement_org_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.number} {self.title}"


class EngagementLine(AuditedModel, PracticeOwnedModel):
    engagement = models.ForeignKey(
        Engagement, on_delete=models.CASCADE, related_name="lines", verbose_name=_("engagement")
    )
    position = models.PositiveSmallIntegerField(_("position"), default=0)
    service = models.ForeignKey(
        Service,
        on_delete=models.PROTECT,
        related_name="engagement_lines",
        verbose_name=_("service"),
    )
    # Snapshot of the service as sold (O-02-T02): later catalogue changes never touch the line.
    description = models.CharField(_("description"), max_length=200)
    billing_type = models.CharField(_("billing"), max_length=12, choices=BillingType.choices)
    unit_label = models.CharField(_("unit"), max_length=40, blank=True)
    tax_code = models.CharField(_("tax code"), max_length=60)
    quantity = models.DecimalField(_("quantity"), max_digits=12, decimal_places=2, default=1)
    unit_price = models.DecimalField(_("unit price"), max_digits=18, decimal_places=2)
    catalogue_price = models.DecimalField(
        _("catalogue price"),
        max_digits=18,
        decimal_places=2,
        help_text=_("The service's price on the engagement date."),
    )
    override_reason = models.CharField(_("price override reason"), max_length=300, blank=True)

    class Meta:
        ordering = ("engagement", "position", "pk")
        verbose_name = _("engagement line")
        verbose_name_plural = _("engagement lines")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="practice_line_quantity_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(unit_price__gte=0) & models.Q(catalogue_price__gte=0),
                name="practice_line_price_not_negative",
            ),
            # A price different from the catalogue's says why (card business rule).
            models.CheckConstraint(
                condition=models.Q(unit_price=models.F("catalogue_price"))
                | ~models.Q(override_reason=""),
                name="practice_line_override_reason",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.engagement.number} · {self.description}"

    @property
    def amount(self) -> Decimal:
        return (self.quantity * self.unit_price).quantize(Decimal("0.01"))


class EngagementTransition(PracticeOwnedModel):
    engagement = models.ForeignKey(
        Engagement,
        on_delete=models.PROTECT,
        related_name="transitions",
        verbose_name=_("engagement"),
    )
    from_status = models.CharField(_("from"), max_length=20, blank=True)
    to_status = models.CharField(_("to"), max_length=20, choices=EngagementStatus.choices)
    actor_label = models.CharField(_("by"), max_length=300, blank=True)
    reason = models.TextField(_("reason"), max_length=1000, blank=True)
    #: How it happened: "" (by hand), "created", "signature", "billing", "generator".
    via = models.CharField(_("via"), max_length=20, blank=True)
    meta = models.JSONField(_("details"), default=dict, blank=True)

    class Meta:
        ordering = ("engagement", "created_at", "pk")
        verbose_name = _("engagement transition")
        verbose_name_plural = _("engagement transitions")
        triggers: ClassVar[list[Any]] = [
            pgtrigger.Protect(name="append_only", operation=pgtrigger.Update | pgtrigger.Delete),
        ]

    def __str__(self) -> str:
        return f"{self.engagement_id}: {self.from_status or '∅'} → {self.to_status}"


class EngagementLetterTemplate(AuditedModel, PracticeOwnedModel):
    name = models.CharField(_("name"), max_length=120)
    version = models.PositiveSmallIntegerField(_("version"), default=1)
    body_en = models.TextField(_("English text"), max_length=20000)
    body_fr = models.TextField(_("French text"), max_length=20000)

    class Meta:
        ordering = ("practice", "-version")
        verbose_name = _("engagement letter template")
        verbose_name_plural = _("engagement letter templates")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["practice", "version"], name="practice_letter_template_version_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} v{self.version}"


class LetterStatus(models.TextChoices):
    SENT = "sent", _("Awaiting signature")
    SIGNED = "signed", _("Signed")
    WITHDRAWN = "withdrawn", _("Withdrawn")


class SignedLetterImmutable(ValidationError):
    pass


class EngagementLetter(AuditedModel, PracticeOwnedModel):
    engagement = models.ForeignKey(
        Engagement, on_delete=models.PROTECT, related_name="letters", verbose_name=_("engagement")
    )
    version = models.PositiveSmallIntegerField(_("version"))
    template = models.ForeignKey(
        EngagementLetterTemplate,
        on_delete=models.PROTECT,
        related_name="letters",
        verbose_name=_("template"),
    )
    language = models.CharField(_("language"), max_length=5, default="en-ca")
    text = models.TextField(_("letter text"))
    document = models.ForeignKey(
        "files.Document",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("letter PDF"),
    )
    sha256 = models.CharField(_("SHA-256 of the PDF"), max_length=64, blank=True)
    status = models.CharField(
        _("status"), max_length=12, choices=LetterStatus.choices, default=LetterStatus.SENT
    )
    sent_at = models.DateTimeField(_("sent at"), null=True, blank=True)
    withdrawn_at = models.DateTimeField(_("withdrawn at"), null=True, blank=True)
    provider = models.CharField(_("signature provider"), max_length=40, default="in_house")
    # Evidence of the signature (O-02-T05).
    signer = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("signed by"),
    )
    signer_name = models.CharField(_("signer's name"), max_length=300, blank=True)
    signer_email = models.CharField(_("signer's email"), max_length=254, blank=True)
    signed_at = models.DateTimeField(_("signed at"), null=True, blank=True)
    signer_ip = models.GenericIPAddressField(_("IP address"), null=True, blank=True)
    signer_user_agent = models.CharField(_("browser"), max_length=500, blank=True)
    consent_text = models.TextField(_("consent"), blank=True)
    certificate = models.ForeignKey(
        "files.Document",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("signature certificate"),
    )
    certificate_sha256 = models.CharField(
        _("SHA-256 of the certificate"), max_length=64, blank=True
    )

    class Meta:
        ordering = ("engagement", "-version")
        verbose_name = _("engagement letter")
        verbose_name_plural = _("engagement letters")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["engagement", "version"], name="practice_letter_version_unique"
            ),
            models.UniqueConstraint(
                fields=["engagement"],
                condition=models.Q(status=LetterStatus.SENT),
                name="practice_letter_one_pending",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=LetterStatus.values),
                name="practice_letter_status_valid",
            ),
            # A signed letter carries its evidence.
            models.CheckConstraint(
                condition=~models.Q(status=LetterStatus.SIGNED)
                | (
                    models.Q(signer__isnull=False, signed_at__isnull=False)
                    & ~models.Q(sha256="")
                    & ~models.Q(consent_text="")
                ),
                name="practice_letter_signed_evidence",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.engagement.number} letter v{self.version}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.pk is not None:
            stored = EngagementLetter._base_manager.filter(pk=self.pk).values("status").first()
            if stored and stored["status"] == LetterStatus.SIGNED:
                raise SignedLetterImmutable(
                    _("A signed letter can't change: issue a new version instead."),
                    code="practice.letter.signed_immutable",
                )
        super().save(*args, **kwargs)


class EngagementView(PracticeOwnedModel):
    user = models.ForeignKey(
        "accounts.User",
        on_delete=models.CASCADE,  # personal preferences go with the person
        related_name="+",
        verbose_name=_("user"),
    )
    name = models.CharField(_("name"), max_length=80)
    filters = models.JSONField(_("filters"), default=dict, blank=True)

    class Meta:
        ordering = ("name",)
        verbose_name = _("saved engagements view")
        verbose_name_plural = _("saved engagements views")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "practice", "user", Lower("name"), name="practice_engagement_view_name_unique"
            ),
        ]

    def __str__(self) -> str:
        return self.name


# ---- Document requests (O-03) -------------------------------------------------------------------

#: ``YYYY-MM`` — the same period format as A-06 documents (``files.models.PERIOD``).
REQUEST_PERIOD = r"^(19|20)\d{2}-(0[1-9]|1[0-2])$"
TAX_YEAR_MIN, TAX_YEAR_MAX = 1990, 2100
ITEM_LABEL_MAX = 200


class DocumentRequestTemplate(AuditedModel, PracticeOwnedModel):
    """A practice's reusable checklist of documents to ask clients for (O-03), optionally seeded
    from a starter template (year end, GST/HST quarter…)."""

    name = models.CharField(_("name"), max_length=120)
    description = models.CharField(_("description"), max_length=500, blank=True)
    #: The original template it was seeded from (``year_end``, ``gst_hst_quarter``…), else empty.
    seed_key = models.CharField(_("starter template"), max_length=40, blank=True, editable=False)
    archived_at = models.DateTimeField(_("archived at"), null=True, blank=True)

    class Meta:
        ordering = ("name",)
        verbose_name = _("document request template")
        verbose_name_plural = _("document request templates")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["practice", "seed_key"],
                condition=~models.Q(seed_key=""),
                name="practice_request_template_seed_once",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class DocumentRequestTemplateItem(AuditedModel, PracticeOwnedModel):
    """One document line of a document request template (O-03)."""

    template = models.ForeignKey(
        DocumentRequestTemplate,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name=_("template"),
    )
    position = models.PositiveSmallIntegerField(_("position"), default=0)
    label = models.CharField(_("label"), max_length=ITEM_LABEL_MAX)
    label_fr = models.CharField(_("French label"), max_length=ITEM_LABEL_MAX, blank=True)
    description = models.CharField(_("description"), max_length=500, blank=True)
    required = models.BooleanField(_("required"), default=True)
    due_offset_days = models.PositiveSmallIntegerField(
        _("due after (days)"),
        null=True,
        blank=True,
        help_text=_("Due this many days after the request is made; empty = the request's date."),
    )

    class Meta:
        ordering = ("template", "position", "id")
        verbose_name = _("document request template item")
        verbose_name_plural = _("document request template items")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(due_offset_days__isnull=True)
                | models.Q(due_offset_days__lte=365),
                name="practice_request_template_item_offset",
            ),
        ]

    def __str__(self) -> str:
        return self.label


class DocumentRequestStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    SENT = "sent", _("Sent")
    COMPLETED = "completed", _("Completed")
    CANCELLED = "cancelled", _("Cancelled")


class DocumentRequestItemStatus(models.TextChoices):
    PENDING = "pending", _("Pending")
    UPLOADED = "uploaded", _("Uploaded")
    ACCEPTED = "accepted", _("Accepted")
    REJECTED = "rejected", _("Rejected")
    NA = "na", _("Not applicable")


class DocumentRequest(AuditedModel, PracticeOwnedModel):
    """A request sent by a practice to a client organisation for a checklist of documents
    (O-03): number, title, due date, status (draft, sent, completed, cancelled)."""

    number = models.CharField(_("number"), max_length=20)
    title = models.CharField(_("title"), max_length=200)
    organisation = models.ForeignKey(
        Organisation,
        on_delete=models.PROTECT,
        related_name="practice_document_requests",
        verbose_name=_("organisation"),
    )
    engagement = models.ForeignKey(
        Engagement,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="document_requests",
        verbose_name=_("engagement"),
    )
    template = models.ForeignKey(
        DocumentRequestTemplate,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="requests",
        verbose_name=_("template"),
    )
    message = models.TextField(_("message to the client"), max_length=2000, blank=True)
    tax_year = models.PositiveSmallIntegerField(_("tax year"), null=True, blank=True)
    period = models.CharField(
        _("period"),
        max_length=7,
        blank=True,
        help_text=_("Month the documents belong to, YYYY-MM."),
    )
    status = models.CharField(
        _("status"),
        max_length=12,
        choices=DocumentRequestStatus.choices,
        default=DocumentRequestStatus.DRAFT,
    )
    due_date = models.DateField(_("due date"), null=True, blank=True)
    sent_at = models.DateTimeField(_("sent at"), null=True, blank=True)
    sent_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("sent by"),
    )
    completed_at = models.DateTimeField(_("completed at"), null=True, blank=True)
    cancelled_at = models.DateTimeField(_("cancelled at"), null=True, blank=True)
    cancelled_reason = models.TextField(_("cancellation reason"), max_length=1000, blank=True)
    #: ``engagement:<id>`` of a request made automatically — one per source (O-03-T12).
    source_key = models.CharField(_("source"), max_length=120, blank=True, editable=False)

    class Meta:
        ordering = ("-created_at", "-number")
        verbose_name = _("document request")
        verbose_name_plural = _("document requests")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["practice", "number"], name="practice_request_number_unique"
            ),
            models.UniqueConstraint(
                fields=["practice", "source_key"],
                condition=~models.Q(source_key=""),
                name="practice_request_one_per_source",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=DocumentRequestStatus.values),
                name="practice_request_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(period="") | models.Q(period__regex=REQUEST_PERIOD),
                name="practice_request_period_format",
            ),
            models.CheckConstraint(
                condition=models.Q(tax_year__isnull=True)
                | models.Q(tax_year__gte=TAX_YEAR_MIN, tax_year__lte=TAX_YEAR_MAX),
                name="practice_request_tax_year_range",
            ),
            # A cancelled request says why.
            models.CheckConstraint(
                condition=~models.Q(status=DocumentRequestStatus.CANCELLED)
                | ~models.Q(cancelled_reason=""),
                name="practice_request_cancel_reason",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["practice", "status"], name="practice_request_status_idx"),
            models.Index(fields=["organisation", "status"], name="practice_request_org_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.number} {self.title}"

    def clean(self) -> None:
        import re

        errors: dict[str, list[ValidationError]] = {}
        if self.period and not re.match(REQUEST_PERIOD, self.period):
            errors["period"] = [
                ValidationError(
                    _("Enter the period as YYYY-MM, e.g. 2026-12."), code="practice.request.period"
                )
            ]
        if self.tax_year is not None and not TAX_YEAR_MIN <= self.tax_year <= TAX_YEAR_MAX:
            errors["tax_year"] = [
                ValidationError(
                    _("Enter a tax year from %(min)d to %(max)d.")
                    % {"min": TAX_YEAR_MIN, "max": TAX_YEAR_MAX},
                    code="practice.request.tax_year",
                )
            ]
        if errors:
            raise ValidationError(errors)


class DocumentRequestItem(AuditedModel, PracticeOwnedModel):
    """One document asked for in a document request (O-03), with its status (pending, uploaded,
    accepted, rejected) and the reviewer's note."""

    request = models.ForeignKey(
        DocumentRequest, on_delete=models.CASCADE, related_name="items", verbose_name=_("request")
    )
    position = models.PositiveSmallIntegerField(_("position"), default=0)
    label = models.CharField(_("label"), max_length=ITEM_LABEL_MAX)
    label_fr = models.CharField(_("French label"), max_length=ITEM_LABEL_MAX, blank=True)
    description = models.CharField(_("description"), max_length=500, blank=True)
    required = models.BooleanField(_("required"), default=True)
    due_date = models.DateField(_("due date"), null=True, blank=True)
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=DocumentRequestItemStatus.choices,
        default=DocumentRequestItemStatus.PENDING,
    )
    na_reason = models.CharField(_("why not applicable"), max_length=500, blank=True)
    review_comment = models.CharField(_("reviewer's comment"), max_length=1000, blank=True)
    reviewed_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("reviewed by"),
    )
    reviewed_at = models.DateTimeField(_("reviewed at"), null=True, blank=True)
    documents = models.ManyToManyField(
        "files.Document",
        through="DocumentRequestUpload",
        related_name="request_items",
        verbose_name=_("documents"),
    )

    class Meta:
        ordering = ("request", "position", "id")
        verbose_name = _("document request item")
        verbose_name_plural = _("document request items")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(status__in=DocumentRequestItemStatus.values),
                name="practice_request_item_status_valid",
            ),
            # Not applicable says why; a rejection tells the client what to fix.
            models.CheckConstraint(
                condition=~models.Q(status=DocumentRequestItemStatus.NA) | ~models.Q(na_reason=""),
                name="practice_request_item_na_reason",
            ),
            models.CheckConstraint(
                condition=~models.Q(status=DocumentRequestItemStatus.REJECTED)
                | ~models.Q(review_comment=""),
                name="practice_request_item_reject_comment",
            ),
        ]

    def __str__(self) -> str:
        return self.label

    def label_in(self, language: str) -> str:
        """The label in ``language`` (``fr…`` → the French label when there is one)."""
        if str(language).lower().startswith("fr") and self.label_fr:
            return self.label_fr
        return self.label


class DocumentRequestUpload(AuditedModel, PracticeOwnedModel):
    """A file a client uploaded for a document request item (O-03), linked to the stored
    document."""

    item = models.ForeignKey(
        DocumentRequestItem,
        on_delete=models.PROTECT,
        related_name="uploads",
        verbose_name=_("item"),
    )
    document = models.ForeignKey(
        "files.Document",
        on_delete=models.PROTECT,
        related_name="request_uploads",
        verbose_name=_("document"),
    )
    uploaded_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("uploaded by"),
    )
    version = models.PositiveSmallIntegerField(_("version"), default=1)
    #: Set when a newer file replaced this one on the item (the history is kept).
    replaced_at = models.DateTimeField(_("replaced at"), null=True, blank=True)
    duplicate = models.BooleanField(
        _("duplicate"),
        default=False,
        help_text=_("The organisation already had this file (same SHA-256): no second copy."),
    )

    class Meta:
        ordering = ("item", "-version")
        verbose_name = _("document request upload")
        verbose_name_plural = _("document request uploads")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["item", "version"], name="practice_request_upload_version_unique"
            ),
            models.UniqueConstraint(
                fields=["item", "document"], name="practice_request_upload_document_once"
            ),
            models.CheckConstraint(
                condition=models.Q(version__gte=1), name="practice_request_upload_version_valid"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.item} v{self.version}"


class DocumentRequestReminder(PracticeOwnedModel):
    """A reminder sent for a document request (O-03): reminder step, the due date reminded, the
    day it was sent and how many people were reminded; one per request, step and due date."""

    request = models.ForeignKey(
        DocumentRequest,
        on_delete=models.CASCADE,
        related_name="reminders",
        verbose_name=_("request"),
    )
    step = models.CharField(_("step"), max_length=12)
    due_date = models.DateField(_("due date reminded"))
    sent_on = models.DateField(_("sent on"))
    recipients = models.PositiveSmallIntegerField(_("people reminded"), default=0)

    class Meta:
        ordering = ("request", "sent_on")
        verbose_name = _("document request reminder")
        verbose_name_plural = _("document request reminders")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["request", "step", "due_date"], name="practice_request_reminder_once"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.request} {self.step}"


# ---- staff tasks (O-06) -------------------------------------------------------------------------

TASK_TITLE_MAX = 200
TASK_CHECKLIST_MAX = 50
TASK_CHECK_LABEL_MAX = 200


class TaskStatus(models.TextChoices):
    TODO = "todo", _("To do")
    DOING = "doing", _("Doing")
    WAITING = "waiting", _("Waiting on client")
    DONE = "done", _("Done")


class TaskPriority(models.TextChoices):
    LOW = "low", _("Low")
    NORMAL = "normal", _("Normal")
    HIGH = "high", _("High")
    URGENT = "urgent", _("Urgent")


class TaskSource(models.TextChoices):
    MANUAL = "manual", _("Manual")
    ENGAGEMENT = "engagement", _("Engagement deliverable")
    DEADLINE = "deadline", _("Deadline")
    DOCUMENT_REQUEST = "document_request", _("Document request")


def validate_checklist(value: Any) -> list[dict[str, Any]]:
    """A task's checklist: a list of at most 50 ``{"label": 1–200 characters, "done": bool}``.

    Returns the normalised list (labels with collapsed spaces) or raises ``ValidationError``
    (code ``practice.task.checklist``) naming the item."""
    if value in (None, ""):
        return []
    code = "practice.task.checklist"
    if not isinstance(value, list):
        raise ValidationError(_("The checklist must be a list of items."), code=code)
    if len(value) > TASK_CHECKLIST_MAX:
        raise ValidationError(
            _("A checklist has at most %(max)d items.") % {"max": TASK_CHECKLIST_MAX}, code=code
        )
    cleaned: list[dict[str, Any]] = []
    for position, item in enumerate(value, start=1):
        label = " ".join(str(item.get("label") or "").split()) if isinstance(item, dict) else ""
        done = item.get("done", False) if isinstance(item, dict) else None
        if (
            not isinstance(item, dict)
            or set(item) - {"label", "done"}
            or not isinstance(done, bool)
            or not label
            or len(label) > TASK_CHECK_LABEL_MAX
        ):
            raise ValidationError(
                _("Checklist item %(n)d needs a label of 1 to %(max)d characters.")
                % {"n": position, "max": TASK_CHECK_LABEL_MAX},
                code=code,
            )
        cleaned.append({"label": label, "done": done})
    return cleaned


class PracticeTask(AuditedModel, PracticeOwnedModel):
    """A task on a practice's task board (O-06): title, client organisation (or the practice's own
    work), status, assignee, due date, priority, checklist and the record that generated it
    (source); flagged when its assignee loses access and it needs reassigning."""

    organisation = models.ForeignKey(
        Organisation,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="practice_tasks",
        verbose_name=_("organisation"),
        help_text=_("The client the task is for; empty for the practice's own work."),
    )
    title = models.CharField(_("title"), max_length=TASK_TITLE_MAX)
    description = models.TextField(_("description"), max_length=5000, blank=True)
    status = models.CharField(
        _("status"), max_length=10, choices=TaskStatus.choices, default=TaskStatus.TODO
    )
    assignee = models.ForeignKey(
        "tenancy.PracticeMember",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="practice_tasks",
        verbose_name=_("assignee"),
    )
    due_date = models.DateField(_("due date"), null=True, blank=True)
    priority = models.CharField(
        _("priority"), max_length=10, choices=TaskPriority.choices, default=TaskPriority.NORMAL
    )
    #: Where a generated task comes from (O-06-T04): its kind and id — one task per source.
    source_type = models.CharField(
        _("source"), max_length=20, choices=TaskSource.choices, default=TaskSource.MANUAL
    )
    source_id = models.CharField(_("source id"), max_length=200, blank=True, default="")
    #: The source's name when the task was made — still shown when the source is deleted.
    source_label = models.CharField(_("source label"), max_length=300, blank=True, default="")
    checklist = models.JSONField(
        _("checklist"), default=list, blank=True, validators=[validate_checklist]
    )
    completed_at = models.DateTimeField(_("completed at"), null=True, blank=True)
    #: The assignee lost access to the organisation (O-06-T06): the task waits for a new assignee.
    needs_reassignment = models.BooleanField(
        _("needs reassignment"), default=False, db_default=False
    )

    class Meta:
        ordering = ("due_date", "created_at", "id")
        verbose_name = _("task")
        verbose_name_plural = _("tasks")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            # Generated tasks are idempotent per source (O-06-T04).
            models.UniqueConstraint(
                fields=["practice", "source_type", "source_id"],
                condition=~models.Q(source_id=""),
                name="practice_task_one_per_source",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=TaskStatus.values),
                name="practice_task_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(priority__in=TaskPriority.values),
                name="practice_task_priority_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(source_type__in=TaskSource.values),
                name="practice_task_source_valid",
            ),
            # A manual task has no source id; a generated one always has one.
            models.CheckConstraint(
                condition=models.Q(source_type=TaskSource.MANUAL, source_id="")
                | (~models.Q(source_type=TaskSource.MANUAL) & ~models.Q(source_id="")),
                name="practice_task_source_id",
            ),
            # Done ⇔ completed_at.
            models.CheckConstraint(
                condition=models.Q(status=TaskStatus.DONE, completed_at__isnull=False)
                | (~models.Q(status=TaskStatus.DONE) & models.Q(completed_at__isnull=True)),
                name="practice_task_completed_at",
            ),
            models.CheckConstraint(
                condition=~models.Q(title=""), name="practice_task_title_required"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["practice", "status"], name="practice_task_status_idx"),
            models.Index(
                fields=["practice", "assignee", "status"], name="practice_task_assignee_idx"
            ),
            models.Index(fields=["organisation", "status"], name="practice_task_org_idx"),
            models.Index(fields=["practice", "due_date"], name="practice_task_due_idx"),
        ]

    def __str__(self) -> str:
        return self.title

    @property
    def is_open(self) -> bool:
        return self.status != TaskStatus.DONE

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}
        if not " ".join((self.title or "").split()):
            errors["title"] = [
                ValidationError(_("Give the task a title."), code="practice.task.title")
            ]
        try:
            self.checklist = validate_checklist(self.checklist)
        except ValidationError as error:
            errors["checklist"] = [error]
        if errors:
            raise ValidationError(errors)
