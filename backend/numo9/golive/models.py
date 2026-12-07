"""Go-live (T-05) models."""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class StepStatus(models.TextChoices):
    PENDING = "pending", _("Pending")
    RUNNING = "running", _("Running")
    DONE = "done", _("Done")
    ROLLED_BACK = "rolled_back", _("Rolled back")
    SKIPPED = "skipped", _("Skipped")


class CutoverStep(models.Model):
    """One step of the go-live cut-over checklist (T-05-T02), seeded from the cut-over runbook
    (``docs/runbook/cutover.md``) by its id; records who started and finished it and when."""

    key = models.CharField(_("step id"), max_length=10, unique=True, help_text=_("e.g. CO-07"))
    position = models.PositiveSmallIntegerField(_("position"))
    phase = models.CharField(_("phase"), max_length=60)
    title = models.TextField(_("step"))
    owner_role = models.CharField(_("owner role"), max_length=60)
    owner_name = models.CharField(
        _("owner"), max_length=120, blank=True, help_text=_("The named person for the window.")
    )
    planned_minutes = models.PositiveIntegerField(_("planned minutes"))
    check_text = models.TextField(_("check"), help_text=_("What proves the step worked."))
    rollback_note = models.TextField(_("rollback"), help_text=_("How to undo the step."))
    status = models.CharField(
        _("status"), max_length=12, choices=StepStatus.choices, default=StepStatus.PENDING
    )
    note = models.TextField(_("note"), blank=True, help_text=_("Latest note (decision, issue)."))
    started_at = models.DateTimeField(_("started at"), null=True, blank=True)
    finished_at = models.DateTimeField(_("finished at"), null=True, blank=True)
    started_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("started by"),
    )
    finished_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("finished by"),
    )
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["position"]
        verbose_name = _("cut-over step")
        verbose_name_plural = _("cut-over steps")

    def __str__(self) -> str:
        return f"{self.key} {self.title[:40]}"

    @property
    def actual_minutes(self) -> int | None:
        if self.started_at is None or self.finished_at is None:
            return None
        return max(0, round((self.finished_at - self.started_at).total_seconds() / 60))
