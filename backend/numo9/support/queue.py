"""The console's support queue and SLA dashboard (T-05H-T09).

``rows(filters, now)`` — the tickets (the mirror of the GitHub "Hypercare" board) with their SLA
timers: filters ``severity``, ``status``, ``module``, ``org`` (public id), ``state``
(``on_track`` / ``at_risk`` / ``breached`` / ``met``), ``open`` (not closed), ``q`` (number or
title); breached first, then at risk, then by acknowledgement deadline.

``acknowledge(item, user)`` — the on-call engineer acknowledges from the queue: status
*Acknowledged*, the acknowledgement clock stops, the ``status/acknowledged`` label goes on the
issue (best effort — the webhook would bring it back anyway), audited.

``kpis(since, now)`` — the dashboard: open tickets by severity, breached and at risk now,
acknowledgement compliance (share of tickets whose acknowledgement deadline has passed or which
were acknowledged, acknowledged on time), resolution compliance for the clocks that ran out or
stopped, median acknowledgement and resolution times in business hours, tickets per module, and
the number received in the period.
"""

from __future__ import annotations

import contextlib
import datetime as dt
from collections import Counter
from collections.abc import Mapping
from statistics import median
from typing import Any

from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone

from . import sla
from .models import Severity, Status, SupportRequest
from .tracker import TrackerError, tracker

ORDER = {sla.BREACHED: 0, sla.AT_RISK: 1, sla.ON_TRACK: 2, sla.MET: 3}


def _queryset(filters: Mapping[str, Any]) -> QuerySet[SupportRequest]:
    found = SupportRequest.objects.select_related("organisation")
    for key in ("severity", "status", "module"):
        values = [v for v in str(filters.get(key) or "").split(",") if v]
        if values:
            found = found.filter(**{f"{key}__in": values})
    if filters.get("org"):
        found = found.filter(organisation__public_id=filters["org"])
    if str(filters.get("open") or "") in ("1", "true"):
        found = found.exclude(status=Status.CLOSED)
    text = str(filters.get("q") or "").strip().lstrip("#")
    if text:
        query = Q(title__icontains=text)
        if text.isdigit():
            query |= Q(pk=int(text)) | Q(github_number=int(text))
        found = found.filter(query)
    return found


def rows(filters: Mapping[str, Any], now: dt.datetime | None = None) -> list[dict[str, Any]]:
    moment = now or timezone.now()
    clock = sla.BusinessClock()
    wanted = {v for v in str(filters.get("state") or "").split(",") if v}
    out: list[dict[str, Any]] = []
    for item in _queryset(filters)[:1000]:
        timers = sla.summary(item, moment, clock)
        if wanted and timers["state"] not in wanted:
            continue
        out.append({"item": item, "sla": timers})
    out.sort(key=lambda r: (ORDER[r["sla"]["state"]], r["sla"]["acknowledge_by"]))
    return out


@transaction.atomic
def acknowledge(item: SupportRequest, user: Any) -> SupportRequest:
    from numo9.audit.service import record

    item = SupportRequest.objects.select_for_update().get(pk=item.pk)
    if item.acknowledged_at is not None:
        return item
    item.acknowledged_at = timezone.now()
    if item.status == Status.RECEIVED:
        item.status = Status.ACKNOWLEDGED
    item.save(update_fields=["acknowledged_at", "status", "updated_at"])
    record(
        "support.request.acknowledged",
        obj=item,
        organisation=None,
        actor=user,
        meta={"issue": item.github_number},
    )
    if item.github_number is not None:
        number = item.github_number
        transaction.on_commit(lambda: _label(number))
    return item


def _label(number: int) -> None:
    # The board catches up at the next triage if this fails; Numo9's record is already right.
    with contextlib.suppress(TrackerError):
        tracker().add_labels(number, ["status/acknowledged"])


def _business_hours(clock: sla.BusinessClock, start: dt.datetime, end: dt.datetime) -> float:
    return clock.between(start, end)


def kpis(since: dt.datetime, now: dt.datetime | None = None) -> dict[str, Any]:
    moment = now or timezone.now()
    clock = sla.BusinessClock()
    period = list(SupportRequest.objects.filter(reported_at__gte=since))
    open_items = list(SupportRequest.objects.exclude(status=Status.CLOSED))
    open_by_severity = Counter(item.severity for item in open_items)
    states_now = Counter(sla.summary(item, moment, clock)["state"] for item in open_items)

    ack_due = ack_on_time = 0
    res_due = res_on_time = 0
    ack_hours: list[float] = []
    res_hours: list[float] = []
    for item in period:
        timers = sla.for_request(item, clock)
        ack = timers.get("acknowledge")
        if ack is not None and (item.acknowledged_at is not None or moment > ack.due):
            ack_due += 1
            ack_on_time += int(ack.state(moment, clock) == sla.MET)
        if item.acknowledged_at is not None:
            ack_hours.append(_business_hours(clock, item.reported_at, item.acknowledged_at))
        resolve = timers.get("resolve")
        if resolve is not None and (item.resolved_at is not None or moment > resolve.due):
            res_due += 1
            res_on_time += int(resolve.state(moment, clock) == sla.MET)
        if item.resolved_at is not None:
            res_hours.append(_business_hours(clock, item.reported_at, item.resolved_at))

    def share(done: int, total: int) -> float | None:
        return round(done / total, 4) if total else None

    return {
        "since": since,
        "generated_at": moment,
        "received": len(period),
        "open": len(open_items),
        "open_by_severity": {sev: open_by_severity.get(sev, 0) for sev in Severity.values},
        "breached": states_now.get(sla.BREACHED, 0),
        "at_risk": states_now.get(sla.AT_RISK, 0),
        "acknowledge": {
            "due": ack_due,
            "on_time": ack_on_time,
            "compliance": share(ack_on_time, ack_due),
            "median_business_hours": round(median(ack_hours), 2) if ack_hours else None,
        },
        "resolve": {
            "due": res_due,
            "on_time": res_on_time,
            "compliance": share(res_on_time, res_due),
            "median_business_hours": round(median(res_hours), 2) if res_hours else None,
        },
        "by_module": [
            {"module": module or "", "count": count}
            for module, count in Counter(item.module for item in period).most_common(10)
        ],
    }
