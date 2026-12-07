"""Training (T-03) models."""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.tenancy.models import OrgOwnedModel


class TrainingOrganisation(OrgOwnedModel):
    """Marks an organisation as the training organisation (T-03-T02): built by
    ``manage.py seed_training_org`` from the U-07 demo seed plus the training scenarios; retired
    (renamed, cancelled, members moved) when the training organisation is reset."""

    seed_version = models.PositiveSmallIntegerField(_("demo seed version"))
    scenario_version = models.PositiveSmallIntegerField(
        _("training scenario version"), help_text=_("Version of the training scenarios built.")
    )
    retired_at = models.DateTimeField(
        _("retired at"), null=True, blank=True, help_text=_("Set when a reset replaced it.")
    )

    class Meta:
        verbose_name = _("training organisation")
        verbose_name_plural = _("training organisations")


class TrainingWatch(models.Model):
    """A training session a person marked as watched in Help › Training (T-03-T15): one row per
    person and session; removing the tick deletes it."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="training_watches",
        verbose_name=_("user"),
    )
    session_id = models.CharField(
        _("session"), max_length=8, help_text=_("Training session id, e.g. S04.")
    )
    watched_at = models.DateTimeField(_("watched at"), auto_now_add=True)

    class Meta:
        verbose_name = _("watched training session")
        verbose_name_plural = _("watched training sessions")
        constraints = [
            models.UniqueConstraint(fields=["user", "session_id"], name="training_watch_once")
        ]

    def __str__(self) -> str:
        return f"{self.session_id} watched by user {self.user_id}"
