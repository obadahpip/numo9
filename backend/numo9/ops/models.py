"""Records the monitoring stack reports to Numo9 (S-04-T12).

``Incident`` — one alert of Alertmanager, by its fingerprint: created when it starts firing,
updated on every notification, closed when Alertmanager sends ``resolved``. The console's
"Operations › Monitoring" page lists them (open first). A platform record: it holds no
organisation's data (alert names, severities, the metric/threshold text of the rule).
"""

from __future__ import annotations

from typing import ClassVar

from django.db import models
from django.utils.translation import gettext_lazy as _


class IncidentStatus(models.TextChoices):
    FIRING = "firing", _("Firing")
    RESOLVED = "resolved", _("Resolved")


class Incident(models.Model):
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
