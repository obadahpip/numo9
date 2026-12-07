"""Records the monitoring stack and the backup jobs report to Numo9 (S-04-T12, S-05-T09).

``Incident`` — one alert of Alertmanager, by its fingerprint: created when it starts firing,
updated on every notification, closed when Alertmanager sends ``resolved``. The console's
"Operations › Monitoring" page lists them (open first). A platform record: it holds no
organisation's data (alert names, severities, the metric/threshold text of the rule).

``BackupRun`` — one run of a backup job reported by the job itself (``POST
/webhooks/backup-report``, infra/backup/pgbackrest/report-backup.sh): pgBackRest full / diff,
documents (restic), nightly verification, archive copies and restore drills, with outcome, times,
size and a short detail. The console's "Operations › Backups & restores" page reads them.
"""

from __future__ import annotations

from typing import ClassVar

from django.db import models
from django.utils.translation import gettext_lazy as _


class IncidentStatus(models.TextChoices):
    FIRING = "firing", _("Firing")
    RESOLVED = "resolved", _("Resolved")


class Incident(models.Model):
    """An alert incident from Alertmanager (S-04): one row per alert fingerprint — alert name,
    severity, service, status (firing / resolved), the runbook entry and when it started, ended
    and was last notified."""

    fingerprint = models.CharField(_("fingerprint"), max_length=64, unique=True)
    alertname = models.CharField(_("alert"), max_length=200)
    severity = models.CharField(_("severity"), max_length=20, blank=True)
    service = models.CharField(_("service"), max_length=50, blank=True)
    status = models.CharField(
        _("status"), max_length=10, choices=IncidentStatus.choices, default=IncidentStatus.FIRING
    )
    summary = models.CharField(_("summary"), max_length=500, blank=True)
    metric = models.CharField(_("metric"), max_length=300, blank=True)
    threshold = models.CharField(_("threshold"), max_length=200, blank=True)
    duration = models.CharField(_("duration"), max_length=20, blank=True)
    runbook = models.CharField(_("runbook"), max_length=10, blank=True)
    runbook_url = models.URLField(_("runbook link"), max_length=300, blank=True)
    labels = models.JSONField(_("labels"), default=dict, blank=True)
    started_at = models.DateTimeField(_("started at"))
    ended_at = models.DateTimeField(_("ended at"), null=True, blank=True)
    last_notified_at = models.DateTimeField(_("last notified at"))
    notifications = models.PositiveIntegerField(_("notifications"), default=1)

    class Meta:
        ordering = ("-started_at",)
        verbose_name = _("incident")
        verbose_name_plural = _("incidents")
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["status", "-started_at"], name="ops_incident_status_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.alertname} [{self.status}]"


class BackupKind(models.TextChoices):
    FULL = "full", _("Full database backup")
    DIFF = "diff", _("Differential database backup")
    DOCUMENTS = "documents", _("Documents backup")
    VERIFY = "verify", _("Backup verification")
    ARCHIVE = "archive", _("Archive copy")
    DRILL = "drill", _("Restore drill")


class BackupRun(models.Model):
    """One backup or restore-verification run reported by the backup job (S-05): kind, success,
    start / finish, size and detail."""

    kind = models.CharField(_("kind"), max_length=12, choices=BackupKind.choices)
    succeeded = models.BooleanField(_("succeeded"))
    started_at = models.DateTimeField(_("started at"))
    finished_at = models.DateTimeField(_("finished at"))
    size_bytes = models.BigIntegerField(_("size (bytes)"), default=0)
    detail = models.CharField(_("detail"), max_length=500, blank=True)
    reported_at = models.DateTimeField(_("reported at"), auto_now_add=True)

    class Meta:
        ordering = ("-finished_at",)
        verbose_name = _("backup run")
        verbose_name_plural = _("backup runs")
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["kind", "-finished_at"], name="ops_backuprun_kind_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.kind} {'ok' if self.succeeded else 'failed'} {self.finished_at:%Y-%m-%d}"

    @property
    def duration_seconds(self) -> int:
        return max(0, int((self.finished_at - self.started_at).total_seconds()))
