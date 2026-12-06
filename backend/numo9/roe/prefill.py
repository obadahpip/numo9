"""Prefill and creation of an ROE (N-09-T08 — the form opens "prefilled block by block").

``prefill(worker)`` suggests the blocks a new ROE of ``worker`` starts with, from what is on
this branch:

- people / HR (M-01, M-02): block 3 payroll reference (employee number), block 10 first day
  worked (hire date, or the day after the last day paid of the worker's previous submitted ROE —
  rehire), blocks 11 / 12 (termination date until payroll says better), block 13 occupation
  (primary position title in force), block 20 language (French for fr-* workers);
- payroll (N-02): block 6 pay-period type from the worker's pay schedule in force on the last
  day (weekly W, bi-weekly B, semi-monthly S, monthly M);
- the organisation: block 16 contact (the person preparing it) and telephone.

**Seam for N-09-T03 / T04** (auto-fill from pay runs, built on the N-04 YTD / insurable data in
parallel — not on this branch): ``PREFILL_PROVIDERS`` — each ``provider(worker, values)`` returns
a dict merged over ``values`` — dates from the pay runs, ``insurable_hours``,
``insurable_earnings``, ``pay_periods`` ``[{"period_number", "amount"}]`` (15C) and ``payments``
``[{"block", "code", "start_date", "end_date", "amount", "period"}]`` (17A / 17B / 17C / 19).
``sources`` names where each block came from, for the form's "prefilled from" hints.

``create_roe(worker, data, user)`` saves a draft from the prefill overlaid with ``data`` (what the
person entered), with the provider's 15C periods and block 17 / 19 lines.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from typing import Any

from django.db import transaction

from numo9.tenancy.context import org_context

from .models import ROE, ROEPayment, ROEPayPeriodEarning, ROEStatus

#: N-09-T03 / T04 seam (module docstring).
PREFILL_PROVIDERS: list[Callable[[Any, dict[str, Any]], dict[str, Any]]] = []

FREQUENCY_TO_TYPE = {"weekly": "W", "biweekly": "B", "semi_monthly": "S", "monthly": "M"}
FIELDS = (
    "payroll_reference",
    "pay_period_type",
    "first_day_worked",
    "last_day_paid",
    "final_pay_period_end",
    "occupation",
    "recall_code",
    "recall_date",
    "insurable_hours",
    "insurable_earnings",
    "contact_name",
    "contact_phone",
    "comments",
    "language",
)


def _occupation(worker: Any, day: dt.date) -> str:
    from numo9.people.models import WorkerAssignment

    row = (
        WorkerAssignment.objects.filter(
            worker=worker, is_primary=True, deleted_at__isnull=True, effective_from__lte=day
        )
        .exclude(effective_to__lt=day)
        .select_related("position")
        .order_by("-effective_from")
        .first()
    )
    return (row.position.title if row and row.position_id else "")[:40]


def _pay_period_type(worker: Any, day: dt.date) -> str:
    from numo9.payroll.run_models import WorkerPay

    row = (
        WorkerPay.objects.filter(worker=worker, deleted_at__isnull=True, effective_from__lte=day)
        .select_related("schedule")
        .order_by("-effective_from")
        .first()
    )
    if row is None:
        return ""
    return FREQUENCY_TO_TYPE.get(str(row.schedule.frequency), "")


def prefill(worker: Any, *, user: Any = None, today: dt.date | None = None) -> dict[str, Any]:
    """Suggested blocks of a new ROE of ``worker`` and where each came from."""
    from numo9.contacts.models import organisation_today
    from numo9.orgsettings.service import get_settings

    organisation = worker.organisation
    day = worker.termination_date or today or organisation_today(organisation)
    values: dict[str, Any] = {}
    sources: dict[str, str] = {}

    def put(name: str, value: Any, source: str) -> None:
        if value not in (None, ""):
            values[name] = value
            sources[name] = source

    with org_context(organisation):
        first = worker.hire_date
        previous = (
            ROE.objects.filter(worker=worker, status=ROEStatus.SUBMITTED, deleted_at__isnull=True)
            .order_by("-last_day_paid")
            .first()
        )
        if previous is not None and previous.last_day_paid >= first:
            first = previous.last_day_paid + dt.timedelta(days=1)
            sources_first = "previous_roe"
        else:
            sources_first = "worker"
        put("payroll_reference", (worker.employee_number or "")[:15], "worker")
        put("first_day_worked", first, sources_first)
        if worker.termination_date:
            put("last_day_paid", worker.termination_date, "worker")
            put("final_pay_period_end", worker.termination_date, "worker")
        put("occupation", _occupation(worker, day), "position")
        put("pay_period_type", _pay_period_type(worker, day), "pay_schedule")
        put("language", "F" if str(worker.language).lower().startswith("fr") else "E", "worker")
        settings = get_settings(organisation)
        name = str(getattr(user, "name", "") or "").strip() if user is not None else ""
        put("contact_name", name[:60], "user")
        put("contact_phone", (settings.phone or "")[:20], "organisation")
        for provider in PREFILL_PROVIDERS:
            extra = provider(worker, dict(values)) or {}
            for key, value in extra.items():
                put(key, value, "payroll")
    return {"values": values, "sources": sources}


def create_roe(worker: Any, data: dict[str, Any], *, user: Any = None) -> ROE:
    """A draft ROE from the prefill overlaid with ``data`` (module docstring)."""
    suggested = prefill(worker, user=user)["values"]
    periods = suggested.pop("pay_periods", None) or []
    payments = suggested.pop("payments", None) or []
    values = {k: v for k, v in suggested.items() if k in FIELDS}
    values.update({k: v for k, v in data.items() if k in FIELDS or k == "reason"})
    organisation = worker.organisation
    with transaction.atomic(), org_context(organisation):
        roe = ROE(organisation=organisation, worker=worker, **values)
        if user is not None and getattr(user, "is_authenticated", False):
            roe.created_by = user
        roe.save()
        for row in periods:
            ROEPayPeriodEarning.objects.create(
                organisation=organisation,
                roe=roe,
                period_number=row["period_number"],
                amount=row["amount"],
            )
        for row in payments:
            ROEPayment(organisation=organisation, roe=roe, **row).save()
    return roe
