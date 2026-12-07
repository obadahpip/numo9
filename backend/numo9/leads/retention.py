"""Lead retention (Q-02-T09): personal data of old leads is removed — PIPEDA "keep it only as long
as needed".

``apply_retention(now)`` (the daily platform job ``numo9.leads.retention``):

- **anonymise** every lead received more than ``NUMO9_LEADS_RETENTION_MONTHS`` (default 24) months
  ago and not anonymised yet: name, email, phone, company, message, number of clients, preferred
  date and the referring page are cleared, ``anonymised_at`` is stamped. What stays is not
  personal: type, province, status, the UTM / referral source, the landing path, the consent box
  states with their time and wording version, and the dates — so funnel and source reports keep
  their counts. The email log rows (A-07) of those leads — the team notification and the
  auto-reply, which repeat the visitor's text — get their address, subject and bodies redacted.
- **delete** leads marked **spam** more than ``NUMO9_LEADS_SPAM_RETENTION_DAYS`` (default 30)
  days ago (nothing in them is worth keeping).

``0`` months turns anonymisation off (a client's own policy may say so; the setting is
configuration, not code). Idempotent: a second run the same day changes nothing. One platform audit
event ``leads.retention.applied`` with the counts and the cut-off (no personal data).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from dateutil.relativedelta import relativedelta
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import Lead, LeadStatus

#: Fields cleared on anonymisation (blank strings; preferred_date → NULL).
PERSONAL_FIELDS = (
    "name",
    "email",
    "phone",
    "company",
    "message",
    "client_count",
    "referrer",
)
REDACTED = "[removed — lead retention]"
REDACTED_EMAIL = "removed@invalid.numo9"


def retention_months() -> int:
    return max(0, int(getattr(settings, "NUMO9_LEADS_RETENTION_MONTHS", 24)))


def spam_retention_days() -> int:
    return max(1, int(getattr(settings, "NUMO9_LEADS_SPAM_RETENTION_DAYS", 30)))


def _redact_email_log(lead_ids: list[str]) -> int:
    if not lead_ids:
        return 0
    from numo9.notifications.models import EmailMessage

    return (
        EmailMessage._base_manager.filter(
            organisation__isnull=True,
            kind__startswith="leads.lead.",
            metadata__lead__in=lead_ids,
        )
        .exclude(subject=REDACTED)
        .update(
            to_email=REDACTED_EMAIL,
            reply_to="",
            subject=REDACTED,
            text_body=REDACTED,
            html_body="",
        )
    )


def apply_retention(now: dt.datetime | None = None) -> dict[str, Any]:
    now = now or timezone.now()
    months = retention_months()
    anonymised = redacted = 0
    cutoff: dt.datetime | None = None
    with transaction.atomic():
        if months:
            cutoff = now - relativedelta(months=months)
            due = Lead.objects.select_for_update(skip_locked=True).filter(
                created_at__lt=cutoff, anonymised_at__isnull=True
            )
            ids = [str(pk) for pk in due.values_list("public_id", flat=True)]
            anonymised = Lead.objects.filter(public_id__in=ids).update(
                **dict.fromkeys(PERSONAL_FIELDS, ""),
                preferred_date=None,
                anonymised_at=now,
                updated_at=now,
            )
            redacted = _redact_email_log(ids)
        spam_cutoff = now - dt.timedelta(days=spam_retention_days())
        deleted, _ = Lead.objects.filter(
            status=LeadStatus.SPAM, created_at__lt=spam_cutoff
        ).delete()
        result = {
            "anonymised": anonymised,
            "emails_redacted": redacted,
            "spam_deleted": deleted,
            "months": months,
            "cutoff": cutoff.isoformat() if cutoff else None,
        }
        if anonymised or deleted:
            from numo9.audit.service import record

            record(
                "leads.retention.applied",
                organisation=None,
                object_type="leads.Lead",
                meta=result,
            )
    return result
