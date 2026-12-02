"""E-05-T03: ExtractionJob (capture item) and ExtractedField, with row-level security."""

import uuid
from decimal import Decimal

import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("contacts", "0020_paymentterm_discount_tax_adjust"),
        ("files", "0002_inbound_address"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ExtractionJob",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "public_id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        unique=True,
                        verbose_name="public ID",
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="created at"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="updated at"),
                ),
                (
                    "deleted_at",
                    models.DateTimeField(
                        blank=True, editable=False, null=True, verbose_name="deleted at"
                    ),
                ),
                (
                    "provider",
                    models.CharField(blank=True, max_length=40, verbose_name="provider"),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("queued", "Waiting to be read"),
                            ("running", "Reading"),
                            ("done", "Read"),
                            ("failed", "Read failed — enter manually"),
                        ],
                        default="queued",
                        max_length=8,
                        verbose_name="status",
                    ),
                ),
                (
                    "review_status",
                    models.CharField(
                        choices=[
                            ("pending", "To review"),
                            ("confirmed", "Confirmed"),
                            ("dismissed", "Dismissed"),
                        ],
                        default="pending",
                        max_length=10,
                        verbose_name="review",
                    ),
                ),
                (
                    "raw_result",
                    models.JSONField(blank=True, default=dict, verbose_name="raw result"),
                ),
                (
                    "duration_ms",
                    models.PositiveIntegerField(
                        blank=True, null=True, verbose_name="duration (ms)"
                    ),
                ),
                (
                    "attempts",
                    models.PositiveSmallIntegerField(default=0, verbose_name="attempts"),
                ),
                (
                    "error_code",
                    models.CharField(blank=True, max_length=80, verbose_name="error code"),
                ),
                (
                    "started_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="started at"),
                ),
                (
                    "finished_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="finished at"),
                ),
                (
                    "notes",
                    models.JSONField(blank=True, default=list, verbose_name="notes"),
                ),
                (
                    "document_date",
                    models.DateField(blank=True, null=True, verbose_name="document date"),
                ),
                (
                    "currency",
                    models.CharField(blank=True, max_length=3, verbose_name="currency"),
                ),
                (
                    "min_confidence",
                    models.DecimalField(
                        blank=True,
                        decimal_places=3,
                        max_digits=4,
                        null=True,
                        verbose_name="lowest confidence",
                    ),
                ),
                (
                    "supplier_match",
                    models.CharField(blank=True, max_length=8, verbose_name="supplier match"),
                ),
                (
                    "lines",
                    models.JSONField(blank=True, default=list, verbose_name="lines"),
                ),
                (
                    "created_kind",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("bill", "Bill"),
                            ("expense", "Expense claim"),
                            ("asset", "Fixed asset"),
                        ],
                        max_length=8,
                        verbose_name="created as",
                    ),
                ),
                (
                    "created_object_id",
                    models.UUIDField(blank=True, null=True, verbose_name="created record"),
                ),
                (
                    "confirmed_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="confirmed at"),
                ),
                (
                    "confirmed_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="confirmed by",
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="created by",
                    ),
                ),
                (
                    "document",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="extraction_jobs",
                        to="files.document",
                        verbose_name="document",
                    ),
                ),
                (
                    "organisation",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="%(app_label)s_%(class)s_set",
                        to="tenancy.organisation",
                        verbose_name="organisation",
                    ),
                ),
                (
                    "supplier",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="contacts.contact",
                        verbose_name="matched supplier",
                    ),
                ),
            ],
            options={
                "verbose_name": "capture item",
                "verbose_name_plural": "capture items",
                "ordering": ("-created_at", "-id"),
            },
        ),
        migrations.CreateModel(
            name="ExtractedField",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "public_id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        unique=True,
                        verbose_name="public ID",
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="created at"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="updated at"),
                ),
                (
                    "deleted_at",
                    models.DateTimeField(
                        blank=True, editable=False, null=True, verbose_name="deleted at"
                    ),
                ),
                ("name", models.CharField(max_length=40, verbose_name="field")),
                ("value", models.TextField(blank=True, verbose_name="value")),
                (
                    "raw_text",
                    models.CharField(blank=True, max_length=300, verbose_name="text read"),
                ),
                (
                    "confidence",
                    models.DecimalField(
                        decimal_places=3,
                        default=Decimal("0"),
                        max_digits=4,
                        validators=[
                            django.core.validators.MinValueValidator(Decimal("0")),
                            django.core.validators.MaxValueValidator(Decimal("1")),
                        ],
                        verbose_name="confidence",
                    ),
                ),
                (
                    "bbox",
                    models.JSONField(blank=True, null=True, verbose_name="region"),
                ),
                (
                    "source",
                    models.CharField(
                        choices=[
                            ("text_layer", "PDF text"),
                            ("ocr", "Read from the image"),
                            ("provider", "Extraction provider"),
                            ("derived", "Worked out from other fields"),
                            ("hint", "Learned from earlier bills"),
                            ("match", "Matched to a record"),
                        ],
                        default="ocr",
                        max_length=12,
                        verbose_name="source",
                    ),
                ),
                (
                    "position",
                    models.PositiveSmallIntegerField(default=0, verbose_name="position"),
                ),
                (
                    "corrected_value",
                    models.TextField(blank=True, verbose_name="confirmed value"),
                ),
                (
                    "corrected",
                    models.BooleanField(
                        default=False,
                        help_text="True when the person changed the proposed value before confirming.",
                        verbose_name="corrected",
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="created by",
                    ),
                ),
                (
                    "organisation",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="%(app_label)s_%(class)s_set",
                        to="tenancy.organisation",
                        verbose_name="organisation",
                    ),
                ),
                (
                    "job",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="fields",
                        to="capture.extractionjob",
                        verbose_name="job",
                    ),
                ),
            ],
            options={
                "verbose_name": "extracted field",
                "verbose_name_plural": "extracted fields",
                "ordering": ("job", "position", "id"),
            },
        ),
        migrations.AddIndex(
            model_name="extractionjob",
            index=models.Index(
                fields=["organisation", "review_status", "-created_at"],
                name="capture_job_review_idx",
            ),
        ),
        migrations.AddConstraint(
            model_name="extractionjob",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["queued", "running", "done", "failed"])),
                name="capture_job_status_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="extractionjob",
            constraint=models.CheckConstraint(
                condition=models.Q(("review_status__in", ["pending", "confirmed", "dismissed"])),
                name="capture_job_review_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="extractionjob",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("created_kind", ""),
                    ("created_kind__in", ["bill", "expense", "asset"]),
                    _connector="OR",
                ),
                name="capture_job_created_kind_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="extractionjob",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("min_confidence__isnull", True),
                    models.Q(("min_confidence__gte", 0), ("min_confidence__lte", 1)),
                    _connector="OR",
                ),
                name="capture_job_min_confidence_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="extractionjob",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("review_status", "confirmed"), _negated=True),
                    models.Q(
                        ("created_object_id__isnull", False),
                        models.Q(("created_kind", ""), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="capture_job_confirmed_has_record",
            ),
        ),
        migrations.AddConstraint(
            model_name="extractionjob",
            constraint=models.UniqueConstraint(
                condition=models.Q(("deleted_at__isnull", True)),
                fields=("document",),
                name="capture_job_one_per_document",
            ),
        ),
        migrations.AddConstraint(
            model_name="extractedfield",
            constraint=models.UniqueConstraint(
                fields=("job", "name"), name="capture_field_once_per_job"
            ),
        ),
        migrations.AddConstraint(
            model_name="extractedfield",
            constraint=models.CheckConstraint(
                condition=models.Q(("confidence__gte", 0), ("confidence__lte", 1)),
                name="capture_field_confidence_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="extractedfield",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "source__in",
                        ["text_layer", "ocr", "provider", "derived", "hint", "match"],
                    )
                ),
                name="capture_field_source_valid",
            ),
        ),
        EnableOrgRLS("capture_extractionjob"),
        EnableOrgRLS("capture_extractedfield"),
    ]
