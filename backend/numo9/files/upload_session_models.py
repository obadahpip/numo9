"""Resumable upload sessions (Y-02-T32): an S3 multipart upload of one file into the documents
inbox, resumable part by part from a phone on a flaky network (``numo9.files.upload_sessions``).
Imported by ``numo9.files.models``."""

from __future__ import annotations

from typing import ClassVar

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.tenancy.models import OrgOwnedModel


class UploadSessionStatus(models.TextChoices):
    OPEN = "open", _("Uploading")
    COMPLETED = "completed", _("Completed")
    FAILED = "failed", _("Failed")


class UploadSession(OrgOwnedModel):
    """One resumable upload (module docstring). ``idempotency_key`` is the client's job key: the
    same person sending the same key gets the same session back, never a second upload."""

    document = models.ForeignKey(
        "files.Document",
        on_delete=models.PROTECT,
        related_name="upload_sessions",
        verbose_name=_("document"),
    )
    #: The document the session ended with: its own, or the organisation's existing copy of the
    #: same file (A-06-T08 duplicate); empty until completed.
    result = models.ForeignKey(
        "files.Document",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("resulting document"),
    )
    idempotency_key = models.CharField(_("idempotency key"), max_length=100)
    filename = models.CharField(_("file name"), max_length=255)
    content_type = models.CharField(_("content type"), max_length=100, blank=True)
    size = models.PositiveBigIntegerField(_("size"))
    sha256 = models.CharField(_("SHA-256"), max_length=64)
    upload_id = models.CharField(_("multipart upload id"), max_length=1024)
    part_size = models.PositiveIntegerField(_("part size"))
    part_count = models.PositiveSmallIntegerField(_("parts"))
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=UploadSessionStatus.choices,
        default=UploadSessionStatus.OPEN,
    )
    error_code = models.CharField(_("error code"), max_length=80, blank=True)
    expires_at = models.DateTimeField(_("expires at"))
    completed_at = models.DateTimeField(_("completed at"), null=True, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=_("uploaded by"),
    )

    class Meta:
        verbose_name = _("upload session")
        verbose_name_plural = _("upload sessions")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["organisation", "uploaded_by", "idempotency_key"],
                name="files_upload_session_idempotency",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=UploadSessionStatus.values),
                name="files_upload_session_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(part_count__gte=1), name="files_upload_session_parts"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.filename} ({self.status})"
