"""New-lead notification to the team (Q-02-T04).

``notify_team(lead)`` — an ``ON_SUBMITTED`` hook (after the lead's transaction commits): under a
row lock, a lead not yet notified gets one email per routed recipient (``routing.py``) through the
A-07 pipeline (``queue_email`` → Celery ``high`` queue → provider; Mailpit in development), kind
``leads.lead.notification``, ``Reply-To`` the visitor so answering reaches them. The email holds
the enquiry and a link to the lead in the platform console (the **console entry**: Console →
Leads, Q-02-T08). ``notified_at`` is stamped in the same transaction, so a second call — a retried
hook, a second worker — sends nothing. Audit: ``leads.lead.notified`` with the recipient count.
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone, translation

from numo9.notifications.mail import queue_email
from numo9.notifications.templating import render_email

from .models import Lead
from .routing import recipients_for

KIND = "leads.lead.notification"
TEMPLATE = "lead_notification"


def console_link(lead: Lead) -> str:
    return f"{settings.FRONTEND_URL}/console/leads?lead={lead.public_id}"


def context(lead: Lead) -> dict[str, Any]:
    return {
        "type": lead.get_type_display(),
        "name": lead.name,
        "email": lead.email,
        "phone": lead.phone,
        "company": lead.company,
        "province": lead.get_province_display() if lead.province else "",
        "message": lead.message,
        "client_count": lead.client_count,
        "preferred_time": lead.get_preferred_time_display() if lead.preferred_time else "",
        "preferred_date": lead.preferred_date.isoformat() if lead.preferred_date else "",
        "source": lead.source,
        "referral_code": lead.referral_code,
        "landing_path": lead.landing_path,
        "language": lead.get_locale_display(),
        "newsletter": lead.consent_newsletter,
        "marketing": lead.consent_marketing,
        "link": console_link(lead),
    }


def notify_team(lead: Lead) -> int:
    """Email the routed recipients once; returns the number of emails queued."""
    with transaction.atomic():
        locked = Lead.objects.select_for_update().filter(pk=lead.pk).first()
        if locked is None or locked.notified_at is not None or locked.anonymised_at is not None:
            return 0
        recipients = recipients_for(locked)
        with translation.override("en-ca"):  # the team reads English (type, province names)
            values = context(locked)
        rendered = render_email(TEMPLATE, values, language="en-ca")
        for address in recipients:
            queue_email(
                address,
                rendered.subject,
                rendered.text,
                html=rendered.html,
                kind=KIND,
                language=rendered.language,
                reply_to=locked.email,
                metadata={"lead": str(locked.public_id)},
            )
        locked.notified_at = timezone.now()
        locked.save(update_fields=["notified_at", "updated_at"])
        from numo9.audit.service import record

        record(
            "leads.lead.notified",
            obj=locked,
            organisation=None,
            object_label=locked.get_type_display(),
            meta={"recipients": len(recipients)},
        )
    return len(recipients)
