"""Daily hypercare log generator (T-05H-T16): ``daily_log(day, organisations)`` → Markdown with
the sections of the template (docs/runbook/hypercare-templates.md#daily-log):

1. **Summary** — the day's figures in one table;
2. **Tickets** — reported that day, resolved that day, every open ticket with its SLA state
   (breached and at risk first) — from the support requests and the SLA timer service;
3. **Alerts** — Alertmanager incidents started or resolved that day, and those still firing;
4. **Nightly integrity** — the latest integrity run started that day (else the latest before):
   counts per check and the failing results;
5. **Exceptions engine** — for each organisation watched: open findings by severity, findings
   first seen that day, its last run;
6. **Notes and actions** — left for people.

The day is an Eastern-time calendar day (00:00–24:00 America/Toronto). No personal data: ticket
titles are already scrubbed; reporters are not named.
"""

from __future__ import annotations

import datetime as dt
from collections import Counter
from collections.abc import Iterable
from typing import Any

from django.db.models import Q
from django.utils import timezone

from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from . import sla
from .integrity import ERROR, FAILED
from .models import IntegrityRun, Severity, Status, SupportRequest

SECTIONS = (
    "1. Summary",
    "2. Tickets",
    "3. Alerts",
    "4. Nightly integrity",
    "5. Exceptions engine",
    "6. Notes and actions",
)
STATE_ORDER = {sla.BREACHED: 0, sla.AT_RISK: 1, sla.ON_TRACK: 2, sla.MET: 3}


def _bounds(day: dt.date) -> tuple[dt.datetime, dt.datetime]:
    start = dt.datetime.combine(day, dt.time(0), tzinfo=sla.ET)
    return start, start + dt.timedelta(days=1)


def _et(moment: dt.datetime | None) -> str:
    return moment.astimezone(sla.ET).strftime("%Y-%m-%d %H:%M") if moment else "—"


def _cell(text: Any) -> str:
    return str(text).replace("|", "/").replace("\n", " ")


def _table(head: list[str], rows: Iterable[list[Any]]) -> list[str]:
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out.extend("| " + " | ".join(_cell(c) for c in row) + " |" for row in rows)
    if len(out) == 2:
        out.append("| " + " | ".join(["—"] * len(head)) + " |")
    return out


def _tickets(start: dt.datetime, end: dt.datetime, now: dt.datetime) -> dict[str, Any]:
    clock = sla.BusinessClock()
    new = list(SupportRequest.objects.filter(reported_at__gte=start, reported_at__lt=end))
    acknowledged = SupportRequest.objects.filter(
        acknowledged_at__gte=start, acknowledged_at__lt=end
    ).count()
    resolved = list(SupportRequest.objects.filter(resolved_at__gte=start, resolved_at__lt=end))
    open_rows = []
    for item in SupportRequest.objects.exclude(status=Status.CLOSED).filter(reported_at__lt=end):
        timers = sla.summary(item, now, clock)
        open_rows.append((item, timers))
    open_rows.sort(key=lambda r: (STATE_ORDER[r[1]["state"]], r[1]["acknowledge_by"]))
    return {
        "new": new,
        "acknowledged": acknowledged,
        "resolved": resolved,
        "open": open_rows,
        "by_severity": Counter(item.severity for item, _ in open_rows),
        "breached": sum(1 for _, t in open_rows if t["state"] == sla.BREACHED),
        "at_risk": sum(1 for _, t in open_rows if t["state"] == sla.AT_RISK),
    }


def _alerts(start: dt.datetime, end: dt.datetime) -> dict[str, list[Any]]:
    from numo9.ops.models import Incident, IncidentStatus

    return {
        "day": list(
            Incident.objects.filter(
                Q(started_at__gte=start, started_at__lt=end)
                | Q(ended_at__gte=start, ended_at__lt=end)
            ).order_by("started_at")
        ),
        "firing": list(
            Incident.objects.filter(status=IncidentStatus.FIRING, started_at__lt=end).order_by(
                "started_at"
            )
        ),
    }


def _integrity(end: dt.datetime) -> IntegrityRun | None:
    return IntegrityRun.objects.filter(started_at__lt=end).order_by("-started_at").first()


def _exceptions(organisation: Organisation, start: dt.datetime, end: dt.datetime) -> dict[str, Any]:
    from numo9.assurance.models import ACTIVE_STATUSES, ExceptionFinding, ExceptionRun

    with org_context(organisation):
        active = ExceptionFinding.objects.filter(status__in=ACTIVE_STATUSES)
        by_severity = Counter(active.values_list("severity", flat=True))
        new = ExceptionFinding.objects.filter(first_seen__gte=start, first_seen__lt=end).count()
        top = list(active.values_list("rule_code", flat=True).order_by("rule_code").distinct()[:10])
        run = ExceptionRun.objects.filter(started_at__lt=end).order_by("-started_at").first()
    return {
        "by_severity": dict(by_severity),
        "new": new,
        "rules": top,
        "last_run": run.started_at if run else None,
        "last_status": run.status if run else "",
    }


def daily_log(
    day: dt.date,
    organisations: Iterable[Organisation],
    *,
    window: str = "",
    number: str = "",
    now: dt.datetime | None = None,
) -> str:
    start, end = _bounds(day)
    moment = min(now or timezone.now(), end)
    watched = list(organisations)
    tickets = _tickets(start, end, moment)
    alerts = _alerts(start, end)
    run = _integrity(end)
    run_failing = [r for r in (run.results if run else []) if r["status"] in (FAILED, ERROR)]
    exceptions = [(org, _exceptions(org, start, end)) for org in watched]

    title = "Hypercare daily log"
    if window:
        title += f" — window {window}"
    if number:
        title += f", day {number}"
    lines = [f"# {title} — {day.isoformat()}", ""]
    lines += [f"Generated {_et(timezone.now())} ET by `manage.py hypercare_daily_log`.", ""]

    lines += [f"## {SECTIONS[0]}", ""]
    open_counts = " · ".join(
        f"{sev.replace('sev-', 'Sev-')} {tickets['by_severity'].get(sev, 0)}"
        for sev in Severity.values
    )
    lines += _table(
        ["Figure", "Value"],
        [
            ["Tickets reported today", len(tickets["new"])],
            ["Tickets acknowledged today", tickets["acknowledged"]],
            ["Tickets resolved today", len(tickets["resolved"])],
            ["Open tickets by severity", open_counts],
            ["SLA breached / at risk (open)", f"{tickets['breached']} / {tickets['at_risk']}"],
            ["Alerts today / still firing", f"{len(alerts['day'])} / {len(alerts['firing'])}"],
            [
                "Nightly integrity",
                "not run"
                if run is None
                else ("all green" if not run_failing else f"{len(run_failing)} failing"),
            ],
            [
                "Exceptions engine — open critical",
                sum(e["by_severity"].get("critical", 0) for _, e in exceptions),
            ],
        ],
    )

    lines += ["", f"## {SECTIONS[1]}", "", "### Reported today", ""]
    lines += _table(
        ["#", "Severity", "Module", "Title", "Reported (ET)", "Status"],
        [
            [i.pk, i.severity, i.module or "—", i.title, _et(i.reported_at), i.status]
            for i in tickets["new"]
        ],
    )
    lines += ["", "### Resolved today", ""]
    lines += _table(
        ["#", "Severity", "Title", "Resolved (ET)"],
        [[i.pk, i.severity, i.title, _et(i.resolved_at)] for i in tickets["resolved"]],
    )
    lines += ["", "### Open, with the SLA clock", ""]
    lines += _table(
        ["#", "Severity", "Title", "Status", "Acknowledge by (ET)", "Resolve by (ET)", "SLA"],
        [
            [
                i.pk,
                i.severity,
                i.title,
                i.status,
                _et(t["acknowledge_by"]),
                _et(t["resolve_by"]),
                t["state"].replace("_", " "),
            ]
            for i, t in tickets["open"]
        ],
    )

    lines += ["", f"## {SECTIONS[2]}", "", "### Today", ""]
    lines += _table(
        ["Alert", "Severity", "Status", "Started (ET)", "Ended (ET)", "Runbook"],
        [
            [a.alertname, a.severity, a.status, _et(a.started_at), _et(a.ended_at), a.runbook]
            for a in alerts["day"]
        ],
    )
    lines += ["", "### Still firing", ""]
    lines += _table(
        ["Alert", "Severity", "Since (ET)", "Summary"],
        [[a.alertname, a.severity, _et(a.started_at), a.summary] for a in alerts["firing"]],
    )

    lines += ["", f"## {SECTIONS[3]}", ""]
    if run is None:
        lines += ["No integrity run yet.", ""]
    else:
        lines += [
            f"Run {run.pk} started {_et(run.started_at)} ET: {run.organisations} organisation(s), "
            f"{run.failures} failing result(s).",
            "",
        ]
        lines += _table(
            ["Check", "Results"],
            [
                [check, ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "—"]
                for check, counts in sorted(run.summary.items())
            ],
        )
        lines += ["", "### Failing", ""]
        lines += _table(
            ["Organisation", "Check", "Result", "Difference"],
            [[r["org_name"], r["check"], r["status"], r["difference"]] for r in run_failing],
        )

    lines += ["", f"## {SECTIONS[4]}", ""]
    lines += _table(
        ["Organisation", "Critical", "Warning", "Info", "New today", "Rules", "Last run (ET)"],
        [
            [
                org.name,
                e["by_severity"].get("critical", 0),
                e["by_severity"].get("warning", 0),
                e["by_severity"].get("info", 0),
                e["new"],
                ", ".join(e["rules"]) or "—",
                f"{_et(e['last_run'])} {e['last_status']}".strip(),
            ]
            for org, e in exceptions
        ],
    )

    lines += [
        "",
        f"## {SECTIONS[5]}",
        "",
        "- Decisions and agreed workarounds:",
        "- Follow-ups (owner, due):",
        "- Reviewed by the incident lead (name, time ET):",
        "",
    ]
    return "\n".join(lines)
