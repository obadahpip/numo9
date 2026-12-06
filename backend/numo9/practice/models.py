"""Practice management models (Phase 4, component O).

Every table here is a practice's own record (``PracticeOwnedModel``, O-01-T02): it belongs to one
practice, is read through the practice API (``/api/v1/practice/…``) and is never part of an
organisation's books, even when it names an organisation the practice serves.

- ``PracticeSettings`` (O-01-T02) — one row per practice: its **billing organisation**, the
  organisation whose books are the practice's own (the practice keeps its books in Numo9 as an
  organisation it serves). Services take their sales tax codes from it (O-01-T05) and engagements
  are invoiced in it (O-02-T10). Empty until the practice sets it up.
"""

from __future__ import annotations

from typing import ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import Organisation, PracticeAssignment, PracticeOwnedModel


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

    class Meta:
        verbose_name = _("practice settings")
        verbose_name_plural = _("practice settings")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=["practice"], name="practice_settings_one_per_practice"),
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
