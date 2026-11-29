"""Exceptions and approvals widget services (K-05-T05): the counts are the **lists' own counts**,
read through the services those lists use, so a widget never disagrees with the page it opens.

- ``exceptions(organisation)`` — the active findings of the assurance engine (K-09: open and
  acknowledged — what the assurance findings list shows by default) per severity, critical
  first, each linking to the list filtered by that severity; ``total``; ``attention`` = open
  critical + warning (the nav badge, K-09-T24); the assurance ``score``.
- ``approvals(user, organisation)`` — the approvals inbox of **this person** (C-04-T08
  ``rbac.inbox.inbox``): per document kind, how many wait and how many they may approve;
  ``waiting`` = what they may approve (the inbox badge), ``total`` = everything listed.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from numo9.tenancy.context import org_context

SEVERITIES = ("critical", "warning", "info")


def exceptions(organisation: Any) -> dict[str, Any]:
    from numo9.assurance.models import ACTIVE_STATUSES, ExceptionFinding, FindingStatus
    from numo9.assurance.score import score_of

    org = organisation.public_id
    with org_context(organisation):
        rows = list(
            ExceptionFinding.objects.values_list("rule_code", "severity", "status").order_by()
        )
    active = Counter(severity for _rule, severity, status in rows if status in ACTIVE_STATUSES)
    open_ = Counter(severity for _rule, severity, status in rows if status == FindingStatus.OPEN)
    return {
        "severities": [
            {
                "severity": severity,
                "count": active.get(severity, 0),
                "href": f"/o/{org}/accounting/assurance?severity={severity}",
            }
            for severity in SEVERITIES
        ],
        "total": sum(active.get(s, 0) for s in SEVERITIES),
        "attention": open_.get("critical", 0) + open_.get("warning", 0),
        "score": score_of(rows),
        "href": f"/o/{org}/accounting/assurance",
    }


def approvals(user: Any, organisation: Any) -> dict[str, Any]:
    from numo9.rbac.inbox import inbox
    from numo9.rbac.resolver import has_perm

    with org_context(organisation):
        body = inbox(user, organisation, has_perm=lambda key: has_perm(user, organisation, key))
    org = organisation.public_id
    return {
        "kinds": [
            {
                "kind": kind["kind"],
                "label": kind["label"],
                "count": kind["count"],
                "can_approve": kind["can_approve"],
                "href": f"/o/{org}/approvals?kind={kind['kind']}",
            }
            for kind in body["kinds"]
            if kind["count"]
        ],
        "waiting": body["counts"]["can_approve"],
        "total": body["counts"]["total"],
        "href": f"/o/{org}/approvals",
    }
