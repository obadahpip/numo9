"""Q-02-T09 — retention job: old leads anonymised, old spam deleted, after configurable months.

Acceptance: old leads anonymised — personal fields cleared (and their email-log copies redacted),
the non-personal facts kept, recent leads untouched; the job is idempotent and on the beat.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.conf import settings
from django.core import mail
from django.test import override_settings
from django.utils import timezone

from numo9.audit.models import AuditEvent
from numo9.leads import notify
from numo9.leads.models import Lead
from numo9.leads.retention import REDACTED, apply_retention
from numo9.leads.tasks import RETENTION_JOB, retention_job
from numo9.notifications.models import EmailMessage
from tests.leads_helpers import make_lead

pytestmark = pytest.mark.django_db
NOW = dt.datetime(2026, 12, 7, 8, 41, tzinfo=dt.UTC)


def _aged(lead: Lead, **delta: Any) -> Lead:
    Lead.objects.filter(pk=lead.pk).update(created_at=NOW - dt.timedelta(**delta))
    lead.refresh_from_db()
    return lead


def _old_lead(**overrides: Any) -> Lead:
    values: dict[str, Any] = {
        "type": "demo",
        "name": "Sam Roy",
        "email": "sam@birchlane.ca",
        "phone": "514 555 0101",
        "company": "Birch Lane Bakery",
        "message": "Call me after 3",
        "province": "QC",
        "client_count": "",
        "preferred_time": "afternoon",
        "preferred_date": dt.date(2024, 1, 10),
        "utm_source": "google",
        "utm_medium": "cpc",
        "referrer": "https://search.example/r",
        "landing_path": "/en/pricing",
        "consent_marketing": True,
        "consent_at": NOW - dt.timedelta(days=800),
        "consent_text_version": "2026-12-v1",
        "status": "won",
    }
    values.update(overrides)
    return _aged(make_lead(**values), days=800)  # > 24 months


@override_settings(NUMO9_LEADS_NOTIFY_EMAILS="inbox@numo9.ca")
def test_old_leads_are_anonymised_recent_ones_kept(
    django_capture_on_commit_callbacks: Any, mail_worker: list[Any]
) -> None:
    old = _old_lead()
    with django_capture_on_commit_callbacks(execute=True):
        notify.notify_team(old)  # its email-log copy repeats the visitor's text
    recent = _aged(make_lead(email="new@example.ca"), days=30)
    result = apply_retention(NOW)
    assert (result["anonymised"], result["emails_redacted"], result["months"]) == (1, 1, 24)
    old.refresh_from_db()
    assert (old.name, old.email, old.phone, old.company, old.message, old.referrer) == (
        "",
        "",
        "",
        "",
        "",
        "",
    )
    assert old.preferred_date is None and old.anonymised_at == NOW
    # not personal: kept for the source and funnel reports
    assert (old.type, old.province, old.status, old.utm_source, old.landing_path) == (
        "demo",
        "QC",
        "won",
        "google",
        "/en/pricing",
    )
    assert old.consent_marketing and old.consent_text_version == "2026-12-v1"
    recent.refresh_from_db()
    assert recent.email == "new@example.ca" and recent.anonymised_at is None
    logged = EmailMessage._base_manager.get(kind=notify.KIND)
    assert logged.subject == REDACTED and "Sam Roy" not in logged.text_body
    assert "sam@birchlane.ca" not in logged.reply_to
    event = AuditEvent._base_manager.get(action="leads.retention.applied")
    assert event.meta["anonymised"] == 1 and "sam" not in str(event.meta).lower()
    # idempotent
    assert apply_retention(NOW)["anonymised"] == 0
    assert AuditEvent._base_manager.filter(action="leads.retention.applied").count() == 1
    assert len(mail.outbox) == 1


@override_settings(NUMO9_LEADS_RETENTION_MONTHS=6)
def test_months_are_configurable() -> None:
    seven = _aged(make_lead(email="a@example.ca"), days=7 * 31)
    five = _aged(make_lead(email="b@example.ca"), days=5 * 30)
    assert apply_retention(NOW)["anonymised"] == 1
    seven.refresh_from_db()
    five.refresh_from_db()
    assert seven.anonymised_at is not None and five.anonymised_at is None


@override_settings(NUMO9_LEADS_RETENTION_MONTHS=0)
def test_zero_months_turns_anonymisation_off() -> None:
    _old_lead()
    assert apply_retention(NOW)["anonymised"] == 0
    assert Lead.objects.filter(anonymised_at__isnull=True).count() == 1


def test_old_spam_is_deleted() -> None:
    old_spam = _aged(make_lead(email="bot@example.ca", status="spam"), days=31)
    new_spam = _aged(make_lead(email="bot2@example.ca", status="spam"), days=3)
    result = apply_retention(NOW)
    assert result["spam_deleted"] == 1
    assert not Lead.objects.filter(pk=old_spam.pk).exists()
    assert Lead.objects.filter(pk=new_spam.pk).exists()


def test_daily_platform_job_on_the_beat() -> None:
    _old_lead()
    entry = settings.CELERY_BEAT_SCHEDULE[RETENTION_JOB]
    assert entry["task"] == RETENTION_JOB == retention_job.name
    assert str(entry["schedule"]._orig_hour) == "3"
    result = retention_job.run()  # the body; beat starts it with start_job
    assert result["anonymised"] == 1
    stamped = Lead.objects.get().anonymised_at
    assert stamped is not None and timezone.now() - stamped < dt.timedelta(minutes=1)
