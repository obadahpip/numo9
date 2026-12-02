"""Receipt and bill capture records (E-05-T03).

``ExtractionJob`` is one reading of one document of the A-06 inbox — the **capture item** the
review screen shows: which provider read it (ADR-0012), its run status (``queued`` → ``running``
→ ``done`` or ``failed`` — "Read failed — enter manually"), the provider's raw result (words with
their boxes, the source and its quality), how long it took and how many attempts it needed; then
the review status (``pending`` → ``confirmed`` or ``dismissed``) and, once confirmed, the draft
record it became (a bill, an expense claim or a fixed asset). A document has at most one live job
(reading it again resets the same job).

``ExtractedField`` is one proposed value of a job — ``date``, ``total``, ``supplier_bn``… — with its
**confidence** in [0, 1] (High ≥ 0.90, Medium ≥ 0.60, Low below, E-05-T07), the region of the page
it was read from (``bbox``: page and normalised box, top-left origin) and, after confirmation, the
value the person kept (``corrected_value`` / ``corrected``) — the log that the accuracy measurement
(E-05-T18) and the supplier hints (E-05-T12) learn from.

Both are organisation records (``OrgOwnedModel``: scoped, public id, soft delete) under PostgreSQL
row-level security.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, ClassVar

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.tenancy.models import OrgOwnedModel

#: Confidence bands (E-05 card): High ≥ 0.90 (green), Medium ≥ 0.60 (amber), Low below (red).
HIGH = Decimal("0.90")
MEDIUM = Decimal("0.60")


def band(confidence: Decimal | float | None) -> str:
    """``high`` / ``medium`` / ``low`` for a confidence (None — a field not found — is low)."""
    if confidence is None:
        return "low"
    value = Decimal(str(confidence))
    if value >= HIGH:
        return "high"
    if value >= MEDIUM:
        return "medium"
    return "low"


class JobStatus(models.TextChoices):
    QUEUED = "queued", _("Waiting to be read")
    RUNNING = "running", _("Reading")
    DONE = "done", _("Read")
    FAILED = "failed", _("Read failed — enter manually")


class ReviewStatus(models.TextChoices):
    PENDING = "pending", _("To review")
    CONFIRMED = "confirmed", _("Confirmed")
    DISMISSED = "dismissed", _("Dismissed")


class CreatedKind(models.TextChoices):
    BILL = "bill", _("Bill")
    EXPENSE = "expense", _("Expense claim")
    ASSET = "asset", _("Fixed asset")


class FieldSource(models.TextChoices):
    TEXT_LAYER = "text_layer", _("PDF text")
    OCR = "ocr", _("Read from the image")
    PROVIDER = "provider", _("Extraction provider")
    DERIVED = "derived", _("Worked out from other fields")
    HINT = "hint", _("Learned from earlier bills")
    MATCH = "match", _("Matched to a record")


def _in(field: str, choices: type[models.TextChoices]) -> models.Q:
    return models.Q(**{f"{field}__in": choices.values})


class ExtractionJob(OrgOwnedModel):
    document = models.ForeignKey(
        "files.Document",
        on_delete=models.PROTECT,
        related_name="extraction_jobs",
        verbose_name=_("document"),
    )
    provider = models.CharField(_("provider"), max_length=40, blank=True)
    status = models.CharField(
        _("status"), max_length=8, choices=JobStatus.choices, default=JobStatus.QUEUED
    )
    review_status = models.CharField(
        _("review"), max_length=10, choices=ReviewStatus.choices, default=ReviewStatus.PENDING
    )
    raw_result = models.JSONField(_("raw result"), default=dict, blank=True)
    duration_ms = models.PositiveIntegerField(_("duration (ms)"), null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(_("attempts"), default=0)
    error_code = models.CharField(_("error code"), max_length=80, blank=True)
    started_at = models.DateTimeField(_("started at"), null=True, blank=True)
    finished_at = models.DateTimeField(_("finished at"), null=True, blank=True)
    #: What the reading noticed: ``rotated``, ``deskewed``, ``several_invoices``, ``credit_note``,
    #: ``provider_region_refused``… (codes, never document text).
    notes = models.JSONField(_("notes"), default=list, blank=True)
    #: The document's date as read (E-05-T13: the period / tax-year tag comes from it).
    document_date = models.DateField(_("document date"), null=True, blank=True)
    currency = models.CharField(_("currency"), max_length=3, blank=True)
    #: The lowest confidence of the job's fields: the list's dot and the bulk-confirm rule.
    min_confidence = models.DecimalField(
        _("lowest confidence"), max_digits=4, decimal_places=3, null=True, blank=True
    )
    supplier = models.ForeignKey(
        "contacts.Contact",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("matched supplier"),
    )
    #: How the supplier was found: ``bn``, ``name`` or empty (none).
    supplier_match = models.CharField(_("supplier match"), max_length=8, blank=True)
    #: Proposed lines: [{description, amount}] (amounts as strings).
    lines = models.JSONField(_("lines"), default=list, blank=True)
    created_kind = models.CharField(
        _("created as"), max_length=8, choices=CreatedKind.choices, blank=True
    )
    created_object_id = models.UUIDField(_("created record"), null=True, blank=True)
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("confirmed by"),
    )
    confirmed_at = models.DateTimeField(_("confirmed at"), null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "-id")
        verbose_name = _("capture item")
        verbose_name_plural = _("capture items")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=_in("status", JobStatus), name="capture_job_status_valid"
            ),
            models.CheckConstraint(
                condition=_in("review_status", ReviewStatus), name="capture_job_review_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(created_kind="") | _in("created_kind", CreatedKind),
                name="capture_job_created_kind_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(min_confidence__isnull=True)
                | models.Q(min_confidence__gte=0, min_confidence__lte=1),
                name="capture_job_min_confidence_range",
            ),
            models.CheckConstraint(
                condition=~models.Q(review_status="confirmed")
                | (models.Q(created_object_id__isnull=False) & ~models.Q(created_kind="")),
                name="capture_job_confirmed_has_record",
            ),
            models.UniqueConstraint(
                fields=("document",),
                condition=models.Q(deleted_at__isnull=True),
                name="capture_job_one_per_document",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=("organisation", "review_status", "-created_at"),
                name="capture_job_review_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.document_id}:{self.status}"

    @property
    def band(self) -> str:
        return band(self.min_confidence)

    def field_map(self) -> dict[str, ExtractedField]:
        return {f.name: f for f in self.fields.all()}

    def as_log(self) -> dict[str, Any]:
        """What may be logged about a job: ids, statuses, counts — never document content."""
        return {
            "capture_job": str(self.public_id),
            "document": str(self.document.public_id) if self.document_id else None,
            "provider": self.provider,
            "status": self.status,
            "attempts": self.attempts,
            "duration_ms": self.duration_ms,
        }


class ExtractedField(OrgOwnedModel):
    job = models.ForeignKey(
        ExtractionJob, on_delete=models.CASCADE, related_name="fields", verbose_name=_("job")
    )
    name = models.CharField(_("field"), max_length=40)
    value = models.TextField(_("value"), blank=True)
    #: The text the value was read from (as printed), for the review screen.
    raw_text = models.CharField(_("text read"), max_length=300, blank=True)
    confidence = models.DecimalField(
        _("confidence"),
        max_digits=4,
        decimal_places=3,
        default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("1"))],
    )
    #: {"page": 1, "x0": .., "y0": .., "x1": .., "y1": ..} — normalised to the page, top-left.
    bbox = models.JSONField(_("region"), null=True, blank=True)
    source = models.CharField(
        _("source"), max_length=12, choices=FieldSource.choices, default=FieldSource.OCR
    )
    position = models.PositiveSmallIntegerField(_("position"), default=0)
    corrected_value = models.TextField(_("confirmed value"), blank=True)
    corrected = models.BooleanField(
        _("corrected"),
        default=False,
        help_text=_("True when the person changed the proposed value before confirming."),
    )

    class Meta:
        ordering = ("job", "position", "id")
        verbose_name = _("extracted field")
        verbose_name_plural = _("extracted fields")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=("job", "name"), name="capture_field_once_per_job"),
            models.CheckConstraint(
                condition=models.Q(confidence__gte=0, confidence__lte=1),
                name="capture_field_confidence_range",
            ),
            models.CheckConstraint(
                condition=_in("source", FieldSource), name="capture_field_source_valid"
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def band(self) -> str:
        return band(self.confidence if self.value else None)


class SupplierHint(OrgOwnedModel):
    """What a supplier's confirmed documents taught (E-05-T12): the expense account and tax code
    the person kept, proposed first on the supplier's next document. One per supplier; each
    confirmation overwrites it and counts (two or more in a row with the same values → High)."""

    contact = models.ForeignKey(
        "contacts.Contact",
        on_delete=models.CASCADE,
        related_name="+",
        verbose_name=_("supplier"),
    )
    account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("account"),
    )
    #: The tax code's stable key (``purchase.ON.standard``): its version is chosen by date.
    tax_code_key = models.CharField(_("tax code"), max_length=60, blank=True)
    #: Confirmations in a row that kept the same account and tax code.
    streak = models.PositiveIntegerField(_("confirmations in a row"), default=0)
    confirmations = models.PositiveIntegerField(_("confirmations"), default=0)
    last_confirmed_at = models.DateTimeField(_("last confirmed at"), null=True, blank=True)

    class Meta:
        ordering = ("organisation", "contact")
        verbose_name = _("supplier hint")
        verbose_name_plural = _("supplier hints")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "contact"),
                condition=models.Q(deleted_at__isnull=True),
                name="capture_hint_one_per_supplier",
            ),
        ]

    def __str__(self) -> str:
        return f"hint:{self.contact_id}"
