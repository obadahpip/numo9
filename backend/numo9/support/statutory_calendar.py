"""Statutory calendar of the warranty (T-05H-T31; Agreement 9.1(c), 15.1).

``calendar(start, months=12)`` → the statutory data events of the 12 months from ``start``,
each with its effective date, the date preparation starts (``prepare_on``), what changes, the
official sources and the procedure:

- **1 January — year change**: CPP / CPP2 / EI / QPP / QPIP constants (maximums, rates,
  exemptions), the CRA **T4127 January edition** and Revenu Québec TP-1015.F, provincial and
  territorial tax tables and rates — prepared from 1 November (the CRA publishes in November);
- **1 July — T4127 July edition** (mid-year changes) — prepared from 1 May;
- **each quarter (1 January, April, July, October)** — sales-tax and corporate rate notices
  (GST/HST, PST, QST, small-business rates), CCA class changes (Income Tax Regulations,
  Schedule II) and a **Bank of Canada FX source check** (the Valet series the rates job reads) —
  prepared from the 1st of the month before.

``due_reminders(today)`` — the events whose preparation starts today or started and has no
ticket yet; ``create_reminders(today)`` (the A-08 job ``numo9.support.statutory_reminders``,
daily) opens one *statutory update* support ticket per event — on GitHub through the tracker,
labelled ``statutory-update`` — once (keyed by the event), so the update is planned in the same
queue as defects. ``render_markdown(events)`` is the calendar published to the client
(``manage.py statutory_calendar``).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from django.db import transaction
from django.utils import timezone

T4127 = "CRA — T4127 Payroll Deductions Formulas (canada.ca)"
CPP_EI = "CRA — CPP contribution rates, maximums and exemptions; EI premium rates and maximums"
RQ = "Revenu Québec — TP-1015.F (source deductions formulas), QPP and QPIP rates"
GST = "CRA and provincial finance ministries — GST/HST, PST and QST rate notices"
CCA = "Income Tax Regulations, Schedule II — capital cost allowance classes"
BOC = "Bank of Canada — Valet API (https://www.bankofcanada.ca/valet)"
PROCEDURE = "docs/runbook/cra-tables-update.md"


@dataclass(frozen=True)
class StatutoryEvent:
    key: str  # stable: "2027-01-01:year-change"
    kind: str  # year_change | t4127_july | quarterly
    effective: dt.date
    prepare_on: dt.date
    title: str
    items: tuple[str, ...]
    sources: tuple[str, ...] = field(default=())
    procedure: str = PROCEDURE


def _month_start(day: dt.date) -> dt.date:
    return day.replace(day=1)


def _add_months(day: dt.date, months: int) -> dt.date:
    index = day.year * 12 + day.month - 1 + months
    return dt.date(index // 12, index % 12 + 1, 1)


def _events_on(effective: dt.date) -> list[StatutoryEvent]:
    found: list[StatutoryEvent] = []
    iso = effective.isoformat()
    if effective.month == 1:
        found.append(
            StatutoryEvent(
                key=f"{iso}:year-change",
                kind="year_change",
                effective=effective,
                prepare_on=dt.date(effective.year - 1, 11, 1),
                title=f"January {effective.year} year change — payroll constants and tables",
                items=(
                    "CPP and CPP2: maximum pensionable earnings, YAMPE, rates, basic exemption",
                    "EI: maximum insurable earnings, employee and employer rates (and Quebec rate)",
                    "QPP and QPIP: rates and maximums (Revenu Québec TP-1015.F)",
                    "CRA T4127 January edition: federal and provincial brackets, rates, "
                    "basic personal amounts, indexing",
                    "Provincial and territorial payroll tax rates and claim codes",
                ),
                sources=(T4127, CPP_EI, RQ),
            )
        )
    if effective.month == 7:
        found.append(
            StatutoryEvent(
                key=f"{iso}:t4127-july",
                kind="t4127_july",
                effective=effective,
                prepare_on=dt.date(effective.year, 5, 1),
                title=f"July {effective.year} — CRA T4127 July edition",
                items=(
                    "CRA T4127 July edition: mid-year federal and provincial changes",
                    "Revenu Québec mid-year changes, if published",
                ),
                sources=(T4127, RQ),
            )
        )
    if effective.month in (1, 4, 7, 10):
        quarter = (effective.month - 1) // 3 + 1
        found.append(
            StatutoryEvent(
                key=f"{iso}:quarterly",
                kind="quarterly",
                effective=effective,
                prepare_on=_add_months(effective, -1),
                title=f"Q{quarter} {effective.year} quarterly statutory review",
                items=(
                    "Sales-tax rate notices: GST/HST, PST, QST (effective-dated rates; end-date "
                    "the old ones)",
                    "Corporate tax rates and small-business limits announced in the quarter",
                    "CCA class changes (Income Tax Regulations, Schedule II)",
                    "Bank of Canada FX source check: the Valet series and publication time the "
                    "rates job reads",
                ),
                sources=(GST, CCA, BOC),
            )
        )
    return found


def calendar(start: dt.date, months: int = 12) -> list[StatutoryEvent]:
    """Every event effective in the ``months`` months from ``start`` (inclusive), by date."""
    first = _month_start(start)
    events: list[StatutoryEvent] = []
    for offset in range(months):
        month = _add_months(first, offset)
        events.extend(e for e in _events_on(month) if e.effective >= start)
    order = {"year_change": 0, "t4127_july": 1, "quarterly": 2}
    return sorted(events, key=lambda e: (e.effective, order[e.kind]))


def due_reminders(today: dt.date) -> list[StatutoryEvent]:
    """Events whose preparation has started and whose effective date is still ahead."""
    return [
        e
        for e in calendar(_add_months(_month_start(today), -2), months=16)
        if e.prepare_on <= today < e.effective
    ]


def create_reminders(today: dt.date | None = None) -> list[int]:
    """One *statutory update* ticket per due event, once; the new ticket numbers."""
    from .models import Kind, Severity, Source, SupportRequest
    from .services import push

    day = today or timezone.localdate()
    created: list[int] = []
    for event in due_reminders(day):
        with transaction.atomic():
            if SupportRequest.objects.filter(context__statutory_key=event.key).exists():
                continue
            item = SupportRequest.objects.create(
                source=Source.IN_APP,
                kind=Kind.STATUTORY_UPDATE,
                severity=Severity.SEV_3,
                module="payroll" if event.kind != "quarterly" else "tax",
                title=f"Statutory update: {event.title} (effective {event.effective})",
                description="\n".join(
                    [
                        f"Effective {event.effective}; preparation from {event.prepare_on}.",
                        "",
                        *(f"- {item}" for item in event.items),
                        "",
                        "Sources: " + ", ".join(event.sources),
                        f"Procedure: {event.procedure}. Load as effective-dated data, run "
                        "`manage.py statutory_diff --edition <file>`, compliance fixtures, "
                        "client confirmation (Agreement 9.1(c)), publish before the effective "
                        "date.",
                    ]
                ),
                context={"statutory_key": event.key, "route": "statutory-calendar"},
                reported_at=timezone.now(),
            )
        push(item)
        created.append(item.pk)
    return created


def render_markdown(events: list[StatutoryEvent], start: dt.date, months: int) -> str:
    end = _add_months(_month_start(start), months) - dt.timedelta(days=1)
    lines = [
        "# Statutory calendar",
        "",
        f"Statutory data updates planned from {start.isoformat()} to {end.isoformat()} "
        "(T-05H-T31; Agreement 9.1(c), 15.1). Generated by `python manage.py "
        "statutory_calendar`; each event opens a *statutory update* ticket on its preparation "
        "date. Every update is loaded as effective-dated data, checked with `manage.py "
        "statutory_diff`, confirmed by the client and published before its effective date — "
        "see [CRA tables and rates update](cra-tables-update.md).",
        "",
        "| Effective | Preparation from | Event | What changes |",
        "|---|---|---|---|",
    ]
    for event in events:
        lines.append(
            f"| {event.effective} | {event.prepare_on} | {event.title} | "
            + "<br>".join(event.items)
            + " |"
        )
    lines += ["", "## Sources", ""]
    for source in sorted({s for e in events for s in e.sources}):
        lines.append(f"- {source}")
    lines += [
        "",
        "Ad-hoc releases are added when an authority publishes an in-year change (a provincial "
        "budget, a rate change announced with short notice).",
        "",
    ]
    return "\n".join(lines)
