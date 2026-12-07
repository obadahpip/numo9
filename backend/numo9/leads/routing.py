"""Lead routing (Q-02-T04): who is told about a new lead.

``recipients_for(lead)``:

1. the **active routing rules** that match the lead — a rule matches when its ``type`` is empty
   or the lead's type, and its ``province`` is empty or the lead's province;
2. among them, the **most specific** win (type + province, then type, then province, then the
   catch-all): their recipients, merged, duplicates removed, in rule order. So "partner leads
   from Quebec → the Quebec partnerships desk" beats "partner leads → partnerships" which beats
   "every lead → the Platform owner inbox";
3. no rule matches → ``NUMO9_LEADS_NOTIFY_EMAILS`` (comma-separated, the Platform owner inbox);
4. that is empty too → every active platform user holding ``platform.leads.manage``.

A lead is never told to nobody unless there is no Platform owner at all (logged).
"""

from __future__ import annotations

import logging

from django.conf import settings

from .access import managers
from .models import Lead, LeadRoutingRule

logger = logging.getLogger("numo9.leads.routing")


def _unique(addresses: list[str]) -> list[str]:
    seen: dict[str, str] = {}
    for address in addresses:
        value = address.strip()
        if value and value.lower() not in seen:
            seen[value.lower()] = value
    return list(seen.values())


def fallback_recipients() -> list[str]:
    raw = getattr(settings, "NUMO9_LEADS_NOTIFY_EMAILS", "") or ""
    configured = _unique(raw.split(",") if isinstance(raw, str) else list(raw))
    if configured:
        return configured
    return _unique([user.email for user in managers() if user.email])


def matching_rules(lead: Lead) -> list[LeadRoutingRule]:
    rules = [rule for rule in LeadRoutingRule.objects.filter(active=True) if rule.matches(lead)]
    if not rules:
        return []
    best = max(rule.specificity for rule in rules)
    return [rule for rule in rules if rule.specificity == best]


def recipients_for(lead: Lead) -> list[str]:
    rules = matching_rules(lead)
    recipients = _unique([a for rule in rules for a in rule.recipients])
    if not recipients:
        recipients = fallback_recipients()
    if not recipients:
        logger.warning("leads.no_recipient", extra={"lead": str(lead.public_id)})
    return recipients
