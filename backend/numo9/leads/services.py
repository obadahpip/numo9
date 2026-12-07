"""Lead workflow (Q-02): the only way leads are created and changed.

``submit(data, locale=…)`` stores one enquiry from the website (already validated by the public
endpoint's serializer): personal fields trimmed, the consent record stamped (a ticked box gets the
time **now** on the server and the wording version the page showed), the source fields kept as
sent (first touch, Q-02-T06). One audit event ``leads.lead.received`` (no personal data in it:
type, province, source). After the transaction commits, every ``ON_SUBMITTED`` hook runs with the
lead (routing + notification Q-02-T04, auto-reply Q-02-T05).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from typing import Any

from django.db import transaction
from django.utils import timezone

from . import consent
from .models import Lead

logger = logging.getLogger("numo9.leads")

#: Called after commit with each new lead.
ON_SUBMITTED: list[Callable[[Lead], object]] = []

TEXT_FIELDS = (
    "name",
    "email",
    "phone",
    "company",
    "province",
    "client_count",
    "preferred_time",
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "referral_code",
    "referrer",
    "landing_path",
)


def _clean(value: Any, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _run_hooks(lead_id: int) -> None:
    lead = Lead.objects.filter(pk=lead_id).first()
    if lead is None:
        return
    for hook in list(ON_SUBMITTED):
        try:
            hook(lead)
        except Exception:  # one failing hook (mail outage) must not stop the others
            logger.exception("leads.hook_failed", extra={"hook": getattr(hook, "__name__", "")})


def submit(data: Mapping[str, Any]) -> Lead:
    lead = Lead(type=data["type"], locale=data.get("locale") or "en-ca")
    for name in TEXT_FIELDS:
        limit = int(getattr(Lead._meta.get_field(name), "max_length", None) or 255)
        setattr(lead, name, _clean(data.get(name), limit))
    lead.email = lead.email.lower()
    lead.message = str(data.get("message") or "").strip()[:5000]
    lead.preferred_date = data.get("preferred_date")
    lead.consent_marketing = bool(data.get("consent_marketing"))
    lead.consent_newsletter = bool(data.get("consent_newsletter"))
    if lead.consent_marketing or lead.consent_newsletter:
        lead.consent_at = timezone.now()
        lead.consent_text_version = data.get("consent_text_version") or consent.CURRENT_VERSION
    with transaction.atomic():
        lead.save()
        from numo9.audit.service import record

        record(
            "leads.lead.received",
            obj=lead,
            organisation=None,
            object_label=lead.get_type_display(),
            meta={
                "type": lead.type,
                "province": lead.province,
                "source": lead.source,
                "consent_marketing": lead.consent_marketing,
                "consent_newsletter": lead.consent_newsletter,
            },
        )
        lead_id = lead.pk
        transaction.on_commit(lambda: _run_hooks(lead_id))
    return lead
