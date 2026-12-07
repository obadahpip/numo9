"""Auto-reply to the visitor (Q-02-T05).

``send_auto_reply(lead)`` — an ``ON_SUBMITTED`` hook after the team notification: one email to the
address the visitor typed, in the visitor's language (``lead.locale``: the page they were on), from
the template ``email/lead_auto_reply/`` (EN / FR variants, wording per type: contact, guided demo
with the preferred time and the instant-demo link, accountant partnership with the accountants'
page, newsletter confirmation with how to unsubscribe). Kind ``leads.lead.auto_reply``; Reply-To
``NUMO9_LEADS_REPLY_TO`` when set, so an answer reaches a person.

**Once**: under a row lock, a lead whose ``auto_reply_sent_at`` is set (or that was anonymised)
gets nothing, so a retried hook or a second worker never sends a second copy; a honeypot hit is
never stored, so it is never answered. An address that bounced or complained recently is skipped
by the A-07 suppression list (logged, not sent).
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone, translation

from numo9.notifications.mail import queue_email
from numo9.notifications.templating import render_email

from .models import Lead

KIND = "leads.lead.auto_reply"
TEMPLATE = "lead_auto_reply"


def _site() -> str:
    return str(getattr(settings, "NUMO9_WEBSITE_URL", settings.FRONTEND_URL)).rstrip("/")


def context(lead: Lead) -> dict[str, Any]:
    prefix = "fr" if lead.locale.startswith("fr") else "en"
    with translation.override(lead.locale):
        preferred_time = lead.get_preferred_time_display() if lead.preferred_time else ""
    return {
        "type": lead.type,
        "name": lead.name,
        "preferred_time": preferred_time,
        "preferred_date": lead.preferred_date.isoformat() if lead.preferred_date else "",
        "demo_link": f"{_site()}/{prefix}/demo",
        "accountants_link": f"{_site()}/{prefix}/accountants",
        "site_link": f"{_site()}/{prefix}",
    }


def send_auto_reply(lead: Lead) -> bool:
    """Send the auto-reply once; returns True when this call queued it."""
    with transaction.atomic():
        locked = Lead.objects.select_for_update().filter(pk=lead.pk).first()
        if locked is None or locked.auto_reply_sent_at is not None or locked.anonymised_at:
            return False
        rendered = render_email(TEMPLATE, context(locked), language=locked.locale)
        queue_email(
            locked.email,
            rendered.subject,
            rendered.text,
            html=rendered.html,
            kind=KIND,
            language=rendered.language,
            reply_to=str(getattr(settings, "NUMO9_LEADS_REPLY_TO", "") or ""),
            metadata={"lead": str(locked.public_id)},
        )
        locked.auto_reply_sent_at = timezone.now()
        locked.save(update_fields=["auto_reply_sent_at", "updated_at"])
    return True
