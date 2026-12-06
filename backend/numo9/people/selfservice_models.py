"""Employee self-service — the worker ↔ user link and the organisation's settings (M-06).

``WorkerUser`` — **the** link between a worker (M-01) and the Numo9 user who signs in as them
(M-06-T02). It replaces the email matching earlier deliverables used as a stop-gap (leave
routing, the timesheet import, policy acknowledgements, the direct-deposit self-submission):

- one live link per worker, and one live link per user **in an organisation** (an employee of two
  organisations has a worker — and a link — in each; the org switcher picks one);
- a row starts either **linked** (``user`` set — HR links an existing member, or the backfill of
  migration 0018) or **invited** (``user`` empty, ``email`` and the A-02 ``invitation`` set —
  "Invite to self-service" on the worker record); accepting that invitation sets the user
  (``numo9.people.worker_users.on_invitation_accepted``);
- ``linked_at`` — when the user was set; ``tour_completed_at`` — the first-login tour was
  finished or skipped (M-06-T11: shown once per person and organisation);
- unlinking soft-deletes the row (history kept; audited as ``people.self_service.unlinked``).

``SelfServiceSettings`` — one row per organisation (created with the defaults when first read):
``terminated_access_days`` — how long after the last day a terminated employee keeps reading
their pay stubs and slips (default 90 days, the M-04 offboarding rule); M-06-T05 adds the
approval switches for direct-deposit and TD1 changes.

Read and write them only through ``numo9.people.worker_users``.
"""

from __future__ import annotations

from typing import ClassVar

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

DEFAULT_TERMINATED_ACCESS_DAYS = 90


class WorkerUser(AuditedModel, OrgOwnedModel):
    """The link between a worker and the user who signs in as them (module docstring)."""

    worker = models.ForeignKey(
        "people.Worker",
        on_delete=models.PROTECT,
        related_name="user_links",
        verbose_name=_("worker"),
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="worker_links",
        verbose_name=_("user"),
    )
    email = models.EmailField(_("invited email"), blank=True)
    invitation = models.ForeignKey(
        "tenancy.Invitation",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("invitation"),
    )
    linked_at = models.DateTimeField(_("linked at"), null=True, blank=True)
    tour_completed_at = models.DateTimeField(_("tour completed at"), null=True, blank=True)

    #: The tour is UI bookkeeping, not worth a history line.
    audit_exclude: ClassVar[frozenset[str]] = frozenset({"tour_completed_at"})

    class Meta:
        ordering = ("organisation", "id")
        verbose_name = _("self-service link")
        verbose_name_plural = _("self-service links")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("worker",),
                condition=models.Q(deleted_at__isnull=True),
                name="people_workeruser_one_per_worker",
            ),
            models.UniqueConstraint(
                fields=("organisation", "user"),
                condition=models.Q(deleted_at__isnull=True, user__isnull=False),
                name="people_workeruser_one_per_user",
            ),
            models.CheckConstraint(
                condition=models.Q(user__isnull=False) | ~models.Q(email=""),
                name="people_workeruser_user_or_email",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.worker_id} ↔ {self.user_id or self.email}"

    @property
    def is_linked(self) -> bool:
        return self.user_id is not None


class SelfServiceSettings(AuditedModel, OrgOwnedModel):
    """The organisation's self-service settings (module docstring)."""

    terminated_access_days = models.PositiveSmallIntegerField(
        _("days terminated employees keep their pay stubs and slips"),
        default=DEFAULT_TERMINATED_ACCESS_DAYS,
    )

    class Meta:
        verbose_name = _("self-service settings")
        verbose_name_plural = _("self-service settings")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation",),
                condition=models.Q(deleted_at__isnull=True),
                name="people_selfservicesettings_one_per_org",
            ),
        ]

    def __str__(self) -> str:
        return f"Self-service settings ({self.organisation_id})"
