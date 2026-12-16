"""Support records of hypercare and warranty (T-05H) — platform data.

``SupportRequest`` — one ticket: reported in the app ("Report a problem", T-05H-T05) or opened on
GitHub with an issue form and mirrored here by the webhook (T-05H-T06). Text is scrubbed of SIN,
bank and card numbers before it is stored or sent anywhere. The GitHub issue is the working copy
for GMA; this row is what the reporter's *My requests* list and the console's support queue read,
with the SLA clock (``numo9.support.sla``).

A platform record (``tenancy.checks.PLATFORM_MODELS``): it names the organisation the reporter was
in, but holds no ledger or personal data of it — only the scrubbed description and the technical
context (route, role keys, app version, last error reference).
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import ClassVar

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.tenancy.models import Organisation


class Severity(models.TextChoices):
    SEV_1 = "sev-1", _("Sev-1 Critical")
    SEV_2 = "sev-2", _("Sev-2 High")
    SEV_3 = "sev-3", _("Sev-3 Medium")
    SEV_4 = "sev-4", _("Sev-4 Low")


class Impact(models.TextChoices):
    """What the reporter picks, in plain words (hypercare plan §3.3)."""

    CANT_WORK = "cant_work", _("I can't work")
    WRONG = "wrong", _("Something is wrong")
    QUESTION = "question", _("Question or suggestion")


class Kind(models.TextChoices):
    DEFECT = "defect", _("Defect")
    REQUEST = "request", _("Request or question")
    WARRANTY_ADJUSTMENT = "warranty_adjustment", _("Warranty adjustment")
    CHANGE_REQUEST = "change_request", _("Change request")
    STATUTORY_UPDATE = "statutory_update", _("Statutory update")
    #: A person asks Numo9 to delete their account (Y-02-T44, store requirement: App Store
    #: 5.1.1(v), Google Play account deletion) — handled by support, confirmed by email.
    ACCOUNT_DELETION = "account_deletion", _("Account deletion request")


class Source(models.TextChoices):
    IN_APP = "in_app", _("In the app")
    GITHUB = "github", _("GitHub issue form")


class Status(models.TextChoices):
    RECEIVED = "received", _("Received")
    ACKNOWLEDGED = "acknowledged", _("Acknowledged")
    IN_PROGRESS = "in_progress", _("In progress")
    FIX_RELEASED = "fix_released", _("Fix released")
    CLOSED = "closed", _("Closed")


class SyncState(models.TextChoices):
    PENDING = "pending", _("Waiting to be sent to GitHub")
    SYNCED = "synced", _("On GitHub")
    FAILED = "failed", _("Sending to GitHub failed")


#: From what the reporter picks to the proposed kind and severity (GMA confirms at triage).
IMPACT_PROPOSAL: dict[str, tuple[str, str]] = {
    Impact.CANT_WORK: (Kind.DEFECT, Severity.SEV_2),
    Impact.WRONG: (Kind.DEFECT, Severity.SEV_3),
    Impact.QUESTION: (Kind.REQUEST, Severity.SEV_4),
}


class SupportRequest(models.Model):
    """A hypercare / warranty ticket (see the module docstring). ``pk`` is the number the
    reporter sees ("request #1234")."""

    public_id = models.UUIDField(_("public ID"), default=uuid.uuid4, unique=True, editable=False)
    source = models.CharField(_("source"), max_length=10, choices=Source.choices)
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("reporter"),
    )
    organisation = models.ForeignKey(
        Organisation,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("organisation"),
    )
    kind = models.CharField(_("kind"), max_length=20, choices=Kind.choices)
    impact = models.CharField(_("impact"), max_length=10, choices=Impact.choices, blank=True)
    severity = models.CharField(_("severity"), max_length=5, choices=Severity.choices)
    module = models.CharField(_("module"), max_length=40, blank=True)
    title = models.CharField(_("title"), max_length=200)
    description = models.TextField(_("description"), blank=True)
    context = models.JSONField(_("context"), default=dict, blank=True)
    screenshot_key = models.CharField(_("screenshot"), max_length=300, blank=True)
    screenshot_type = models.CharField(_("screenshot type"), max_length=50, blank=True)
    screenshot_size = models.PositiveIntegerField(_("screenshot size"), default=0)
    status = models.CharField(
        _("status"), max_length=15, choices=Status.choices, default=Status.RECEIVED
    )
    github_number = models.PositiveIntegerField(_("GitHub issue"), null=True, blank=True)
    github_url = models.URLField(_("GitHub link"), max_length=300, blank=True)
    sync_state = models.CharField(
        _("GitHub sync"), max_length=10, choices=SyncState.choices, default=SyncState.PENDING
    )
    sync_error = models.CharField(_("GitHub sync error"), max_length=300, blank=True)
    sync_attempts = models.PositiveSmallIntegerField(_("GitHub sync attempts"), default=0)
    target_release = models.CharField(_("target release"), max_length=50, blank=True)
    reported_at = models.DateTimeField(_("reported at"))
    acknowledged_at = models.DateTimeField(_("acknowledged at"), null=True, blank=True)
    resolved_at = models.DateTimeField(_("resolved at"), null=True, blank=True)
    closed_at = models.DateTimeField(_("closed at"), null=True, blank=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ("-reported_at",)
        verbose_name = _("support request")
        verbose_name_plural = _("support requests")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["github_number"],
                condition=models.Q(github_number__isnull=False),
                name="support_request_github_number_uniq",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["reporter", "-reported_at"], name="support_req_reporter_idx"),
            models.Index(fields=["status", "severity"], name="support_req_status_idx"),
            models.Index(fields=["sync_state"], name="support_req_sync_idx"),
        ]

    def __str__(self) -> str:
        return f"#{self.pk} {self.title}"

    def audit_label(self) -> str:
        return f"Support request #{self.pk}"


class DataAccessGrant(models.Model):
    """A just-in-time read-only database role for one ticket (T-05H-T07, Agreement §14).

    Created by ``manage.py data_access grant`` only with a support ticket, the client's written
    authorisation and a GMA approver other than the requester; the PostgreSQL role it names
    expires by itself (``VALID UNTIL``, at most 4 hours) and is dropped by
    ``numo9.support.expire_data_access``. Granting, revoking and expiry are audited with
    ``ticket=`` and commented on the ticket's GitHub issue.
    """

    public_id = models.UUIDField(_("public ID"), default=uuid.uuid4, unique=True, editable=False)
    request = models.ForeignKey(
        SupportRequest,
        on_delete=models.PROTECT,
        related_name="data_access_grants",
        verbose_name=_("ticket"),
    )
    organisation = models.ForeignKey(
        Organisation,
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=_("organisation"),
    )
    role_name = models.CharField(_("database role"), max_length=63, unique=True)
    requested_by = models.CharField(_("requested by"), max_length=200)
    approved_by = models.CharField(_("approved by"), max_length=200)
    client_authorisation = models.CharField(_("client authorisation"), max_length=500)
    reason = models.CharField(_("reason"), max_length=500)
    granted_at = models.DateTimeField(_("granted at"))
    expires_at = models.DateTimeField(_("expires at"))
    revoked_at = models.DateTimeField(_("revoked at"), null=True, blank=True)
    revoked_reason = models.CharField(_("revoked because"), max_length=200, blank=True)

    class Meta:
        ordering = ("-granted_at",)
        verbose_name = _("data access grant")
        verbose_name_plural = _("data access grants")

    def __str__(self) -> str:
        return f"{self.role_name} (#{self.request_id})"

    def audit_label(self) -> str:
        return f"Data access {self.role_name}"


class IntegrityRun(models.Model):
    """One run of the nightly integrity check suite (T-05H-T13, ``numo9.support.integrity``):
    per organisation and check the status (ok / failed / skipped / error), the difference and up
    to 20 details. Platform monitoring data: figures and names of accounts and contacts with a
    difference, no personal data."""

    started_at = models.DateTimeField(_("started at"))
    finished_at = models.DateTimeField(_("finished at"))
    organisations = models.PositiveIntegerField(_("organisations"), default=0)
    failures = models.PositiveIntegerField(_("failures"), default=0)
    summary = models.JSONField(_("summary"), default=dict, blank=True)
    results = models.JSONField(_("results"), default=list, blank=True)

    class Meta:
        ordering = ("-started_at",)
        verbose_name = _("integrity run")
        verbose_name_plural = _("integrity runs")

    def __str__(self) -> str:
        return f"Integrity {self.started_at:%Y-%m-%d} ({self.failures} failing)"


class AdjustmentDecision(models.TextChoices):
    PENDING = "pending", _("Not decided")
    ADJUSTMENT = "adjustment", _("Warranty adjustment")
    CHANGE_REQUEST = "change_request", _("Change request")
    DECLINED = "declined", _("Declined")


class AdjustmentStatus(models.TextChoices):
    OPEN = "open", _("Open")
    SCHEDULED = "scheduled", _("Scheduled")
    DELIVERED = "delivered", _("Delivered")
    CLOSED = "closed", _("Closed")


class WarrantyAdjustment(models.Model):
    """One entry of the warranty feature-adjustment register (T-05H-T35; Agreement 12.3, §11).

    Opened from the *Warranty feature adjustment* issue form (mirrored by the webhook) or by
    ``manage.py warranty_register add``; triage records the effort estimate against the task-card
    size, the decision — adjustment (refines an existing Schedule A module, comparable effort to a
    task card) or change request under §11 — and the target release. The register's monthly
    export and the GitHub "Warranty register" view read it."""

    public_id = models.UUIDField(_("public ID"), default=uuid.uuid4, unique=True, editable=False)
    request = models.OneToOneField(
        SupportRequest,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="warranty_adjustment",
        verbose_name=_("ticket"),
    )
    title = models.CharField(_("request"), max_length=200)
    module = models.CharField(_("module"), max_length=40)
    schedule_a_item = models.CharField(_("Schedule A item"), max_length=40)
    requested_by = models.CharField(_("requested by"), max_length=200)
    requested_on = models.DateField(_("requested on"))
    current_behaviour = models.TextField(_("current behaviour"), blank=True)
    wanted_behaviour = models.TextField(_("wanted behaviour"), blank=True)
    refines_existing = models.BooleanField(
        _("refines an existing Schedule A module"), null=True, blank=True
    )
    effort_hours = models.DecimalField(
        _("effort estimate (hours)"), max_digits=6, decimal_places=1, null=True, blank=True
    )
    task_card_hours = models.DecimalField(
        _("task-card size (hours)"), max_digits=4, decimal_places=1, default=Decimal("1.5")
    )
    decision = models.CharField(
        _("decision"),
        max_length=15,
        choices=AdjustmentDecision.choices,
        default=AdjustmentDecision.PENDING,
    )
    decision_reason = models.CharField(_("decision reason"), max_length=500, blank=True)
    decided_by = models.CharField(_("decided by"), max_length=200, blank=True)
    decided_on = models.DateField(_("decided on"), null=True, blank=True)
    target_release = models.CharField(_("target release"), max_length=50, blank=True)
    status = models.CharField(
        _("status"), max_length=10, choices=AdjustmentStatus.choices, default=AdjustmentStatus.OPEN
    )
    delivered_on = models.DateField(_("delivered on"), null=True, blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ("-requested_on", "-pk")
        verbose_name = _("warranty adjustment")
        verbose_name_plural = _("warranty adjustments")

    def __str__(self) -> str:
        return f"WA-{self.pk} {self.title}"

    def audit_label(self) -> str:
        return f"Warranty register WA-{self.pk}"
