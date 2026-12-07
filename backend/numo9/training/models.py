"""Training (T-03) models."""

from __future__ import annotations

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
