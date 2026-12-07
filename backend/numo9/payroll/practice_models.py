"""The organisation's practice payroll access (N-10-T02).

Imported by ``numo9.payroll.models``. ``PracticePayrollAccess`` — at most one row per organisation:
what the practice's **Payroll specialist** role may do in it, as two lists of organisation
permission keys of the payroll / HR modules:

- ``granted`` — the permissions that are off for practice specialists until the organisation
  grants them (``practice_access.GRANT_ONLY``: approving pay runs, revealing the full SIN);
- ``withheld`` — permissions of the role's default set the organisation takes away.

No row = the defaults. Organisation data (RLS); every change is in the audit log
(``AuditedModel``). The rules and the resolver policy are in ``numo9.payroll.practice_access``.
"""

from __future__ import annotations

from typing import ClassVar

from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel


class PracticePayrollAccess(AuditedModel, OrgOwnedModel):
    """What the practice's payroll specialists may do in this organisation (module docstring)."""

    granted = models.JSONField(
        _("granted to payroll specialists"),
        default=list,
        blank=True,
        help_text=_("Permissions off by default that the organisation grants (e.g. reveal SIN)."),
    )
    withheld = models.JSONField(
        _("withheld from payroll specialists"),
        default=list,
        blank=True,
        help_text=_("Permissions of the payroll specialist role the organisation takes away."),
    )

    class Meta:
        ordering = ("id",)
        verbose_name = _("practice payroll access")
        verbose_name_plural = _("practice payroll access")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["organisation"],
                condition=models.Q(deleted_at__isnull=True),
                name="payroll_practice_access_one_per_org",
            ),
        ]

    def __str__(self) -> str:
        return str(_("Practice payroll access"))
