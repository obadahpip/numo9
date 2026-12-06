"""Pay stubs (N-05-T04, T10).

Imported by ``numo9.payroll.models`` (Django finds the models there). Organisation data
(``OrgOwnedModel``, row-level security).

``PayStubBatch`` — one generation of stubs for a posted run: the initial generation after posting
(``kind`` initial) or a re-issue (``reissue``, N-05-T10); ``status`` queued → running → done
(every stub ready), partial (some failed — they can be retried) or failed; ``total`` / ``ready`` /
``failed`` counts, the chord's ``chunks``, the A-08 ``job`` that started it, who and when.

``PayStub`` — one employee's stub of a run, **versioned**:

- ``line`` / ``worker`` / ``run`` — the posted pay-run line it shows (PROTECT: a line with a stub
  is never deleted); ``version`` 1, 2… (unique per line); ``is_current`` — the version
  self-service and the payroll viewer show (one per line); older versions are kept, never
  changed (``replaces`` / ``replaced_by`` link them);
- ``data`` — the ``StubData`` JSON as issued (``numo9.payroll.stub_data``): what the employee saw
  stays what was issued even if the run is corrected later; ``net`` — its net pay; ``language``;
- the PDF in A-06 object storage: ``file_key`` (organisation-prefixed, ``numo9.files.storage``),
  ``file_name``, ``size``, ``sha256``; ``status`` pending → ready, or failed with ``error``;
  ``generated_at``;
- a re-issue's ``reason`` (required), ``source_run`` (the correction run behind it, if any) and
  ``created_by``;
- the email to the employee (N-05-T05): ``emailed_at`` and the A-07 ``email`` message — set once,
  so a stub is emailed at most once (a re-issue is a new stub, emailed again).

Never edited after it is ready: a correction is a new version (N-05-T10).
"""

from __future__ import annotations

from typing import ClassVar

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.tenancy.models import OrgOwnedModel

from .run_models import PayRun, PayRunLine, money_field


class PayStubStatus(models.TextChoices):
    PENDING = "pending", _("Being made")
    READY = "ready", _("Ready")
    FAILED = "failed", _("Failed")


class PayStubBatchKind(models.TextChoices):
    INITIAL = "initial", _("After posting")
    REISSUE = "reissue", _("Re-issue")


class PayStubBatchStatus(models.TextChoices):
    QUEUED = "queued", _("Queued")
    RUNNING = "running", _("Making stubs")
    DONE = "done", _("Ready")
    PARTIAL = "partial", _("Some stubs failed")
    FAILED = "failed", _("Failed")


class PayStubBatch(OrgOwnedModel):
    """One generation of stubs for a run (module docstring)."""

    run = models.ForeignKey(
        PayRun, on_delete=models.PROTECT, related_name="stub_batches", verbose_name=_("pay run")
    )
    kind = models.CharField(
        _("kind"), max_length=10, choices=PayStubBatchKind.choices, default=PayStubBatchKind.INITIAL
    )
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=PayStubBatchStatus.choices,
        default=PayStubBatchStatus.QUEUED,
    )
    total = models.PositiveIntegerField(_("stubs"), default=0)
    ready = models.PositiveIntegerField(_("ready"), default=0)
    failed = models.PositiveIntegerField(_("failed"), default=0)
    chunks = models.PositiveIntegerField(_("chunks"), default=0)
    job = models.ForeignKey(
        "jobs.JobRun",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("background job"),
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("started by"),
    )
    started_at = models.DateTimeField(_("started at"), null=True, blank=True)
    finished_at = models.DateTimeField(_("finished at"), null=True, blank=True)

    class Meta:
        ordering = ("run", "-created_at", "-id")
        verbose_name = _("pay stub generation")
        verbose_name_plural = _("pay stub generations")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(kind__in=PayStubBatchKind.values),
                name="payroll_stubbatch_kind_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=PayStubBatchStatus.values),
                name="payroll_stubbatch_status_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.run} · {self.get_kind_display()} · {self.get_status_display()}"


class PayStub(OrgOwnedModel):
    """One employee's stub of a run, one row per version (module docstring)."""

    run = models.ForeignKey(
        PayRun, on_delete=models.PROTECT, related_name="stubs", verbose_name=_("pay run")
    )
    line = models.ForeignKey(
        PayRunLine, on_delete=models.PROTECT, related_name="stubs", verbose_name=_("pay run line")
    )
    worker = models.ForeignKey(
        "people.Worker",
        on_delete=models.PROTECT,
        related_name="pay_stubs",
        verbose_name=_("employee"),
    )
    batch = models.ForeignKey(
        PayStubBatch,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="stubs",
        verbose_name=_("generation"),
    )
    version = models.PositiveSmallIntegerField(_("version"), default=1)
    is_current = models.BooleanField(_("current version"), default=True)
    status = models.CharField(
        _("status"), max_length=10, choices=PayStubStatus.choices, default=PayStubStatus.PENDING
    )
    language = models.CharField(_("language"), max_length=5, blank=True)
    data = models.JSONField(_("stub figures"), default=dict, blank=True)
    net = money_field(_("net pay"))
    file_key = models.CharField(_("storage key"), max_length=512, blank=True, editable=False)
    file_name = models.CharField(_("file name"), max_length=200, blank=True)
    size = models.PositiveIntegerField(_("size (bytes)"), default=0)
    sha256 = models.CharField(_("SHA-256"), max_length=64, blank=True, editable=False)
    error = models.CharField(_("error"), max_length=500, blank=True)
    generated_at = models.DateTimeField(_("generated at"), null=True, blank=True)
    reason = models.CharField(_("reason for the re-issue"), max_length=500, blank=True)
    replaces = models.OneToOneField(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="replaced_by",
        verbose_name=_("replaces"),
    )
    source_run = models.ForeignKey(
        PayRun,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("correction run"),
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("created by"),
    )
    emailed_at = models.DateTimeField(_("emailed at"), null=True, blank=True)
    email = models.ForeignKey(
        "notifications.EmailMessage",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("email"),
    )

    class Meta:
        ordering = ("run", "worker", "-version")
        verbose_name = _("pay stub")
        verbose_name_plural = _("pay stubs")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("line", "version"), name="payroll_stub_one_per_line_version"
            ),
            models.UniqueConstraint(
                fields=("line",),
                condition=models.Q(is_current=True, deleted_at__isnull=True),
                name="payroll_stub_one_current_per_line",
            ),
            models.CheckConstraint(
                condition=models.Q(version__gte=1), name="payroll_stub_version_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=PayStubStatus.values),
                name="payroll_stub_status_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(status=PayStubStatus.READY) | ~models.Q(file_key=""),
                name="payroll_stub_ready_has_file",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=("organisation", "worker", "is_current"), name="payroll_stub_worker"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.run} · {self.worker} · v{self.version}"
