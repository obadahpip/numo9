"""Deadline generators (O-04-T04 … T07): each reads one source of an organisation and returns the
deadlines it implies as ``Planned`` rows (nothing is written here — the upsert engine,
``numo9.deadlines.engine``, stores them by natural key).

Every generator works from the **nominal** due date its rule gives and rolls it with the type's
``DeadlineRule`` (``calendar.Roller``: next business day on the CRA's / Revenu Québec's holidays by
default); ``due_at`` is 23:59:59 of the rolled date in the organisation's time zone.

- **GST/HST and QST** (T04, ``sales_tax``) — every G-03a ``FilingPeriod`` of the organisation's RT
  and QST registrations (stub, custom and regular periods alike; a switch of frequency has already
  re-cut the periods): a **return** and a **payment** deadline per period — one month after a
  monthly or quarterly period, three months after an annual one (15 June / 30 April for an
  individual with a calendar year, ``data/filing_due_rules.json``) — and, for an **annual**
  period, the four quarterly **instalments** (one month after each fiscal quarter, G-03a-T09;
  type ``*_payment``, key suffix ``i1`` … ``i4``). A period starting while the registration is
  stopped (G-03b) gives nothing: no new deadlines after a stop. Amounts come from G-09's
  obligations when they exist (the prepared return's balance owing).

- **Payroll remittances** (T05, ``payroll``) — from the N-07 remitter profiles: the remitting
  periods of the remitter type in force (``remittances.schedule.periods``: quarterly, regular
  monthly, accelerated threshold 1 twice a month, threshold 2 four times a month) from today to
  ``PAYROLL_HORIZON_MONTHS`` ahead, due as N-07's rule data says (the 15th of the next month, the
  25th / 10th, three working days after); a period already past is a deadline only when N-07
  computed a remittance for it (a pay run in the period — nothing is owed otherwise), so the
  remittances themselves give the past and the Revenu Québec rows (key suffix ``rq``, as N-07's
  ``events.natural_key``). Amounts are the remittances' amounts.

Deadlines of periods ended before the history window (``Context.window_start``) are left out
unless still open (an unfiled old period stays overdue); the future is bounded by the sources'
own horizons (G-03a keeps 24 months of periods).
"""

from __future__ import annotations

import calendar as _calendar
import datetime as dt
import zoneinfo
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from dateutil.relativedelta import relativedelta

from .calendar import Roller
from .keys import natural_key
from .models import DeadlineType

ONE_DAY = dt.timedelta(days=1)
END_OF_DAY = dt.time(23, 59, 59)
#: History kept by the generators: periods that ended within this many years before today.
HISTORY_YEARS = 2
#: How far ahead payroll remitting periods are planned.
PAYROLL_HORIZON_MONTHS = 12


@dataclass
class Planned:
    """A deadline a source implies (the fields of ``Deadline`` the engine writes)."""

    type: str
    natural_key: str
    label: str
    nominal_due_date: dt.date
    due_date: dt.date
    due_at: dt.datetime
    registration: Any = None
    registration_ref: str = "-"
    period_start: dt.date | None = None
    period_end: dt.date | None = None
    amount: Decimal | None = None
    source_type: str = ""
    source_ref: str = ""
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class Context:
    organisation: Any
    today: dt.date
    settings: Any = None
    roller: Roller = field(default_factory=Roller)
    zone: zoneinfo.ZoneInfo = field(default_factory=lambda: zoneinfo.ZoneInfo("America/Toronto"))

    @classmethod
    def of(cls, organisation: Any, today: dt.date | None = None) -> Context:
        from numo9.contacts.models import organisation_today
        from numo9.orgsettings.service import get_settings
        from numo9.tenancy.models import DEFAULT_TIME_ZONE

        settings = get_settings(organisation)
        province = str(getattr(settings, "mailing_province", "") or "")
        zone = zoneinfo.ZoneInfo(getattr(organisation, "time_zone", "") or DEFAULT_TIME_ZONE)
        return cls(
            organisation=organisation,
            today=today or organisation_today(organisation),
            settings=settings,
            roller=Roller(province),
            zone=zone,
        )

    @property
    def window_start(self) -> dt.date:
        return dt.date(self.today.year - HISTORY_YEARS, 1, 1)

    def due_at(self, day: dt.date) -> dt.datetime:
        """23:59:59 of ``day`` in the organisation's time zone."""
        return dt.datetime.combine(day, END_OF_DAY, tzinfo=self.zone)

    def plan(
        self,
        type_: str,
        nominal: dt.date,
        *,
        registration: Any = None,
        period: dt.date | str | None = None,
        suffix: str = "",
        label: str = "",
        **values: Any,
    ) -> Planned:
        rolled = self.roller.roll(type_, nominal)
        details = dict(values.pop("details", {}) or {})
        if rolled.rolled:
            details["rolled"] = rolled.as_dict()
        if not rolled.checked:
            details["holidays_checked"] = False
        return Planned(
            type=type_,
            natural_key=natural_key(self.organisation, type_, registration, period, suffix),
            label=label,
            nominal_due_date=nominal,
            due_date=rolled.date,
            due_at=self.due_at(rolled.date),
            registration=registration,
            registration_ref=registration.display_number if registration is not None else "-",
            details=details,
            **values,
        )


def month_end(day: dt.date) -> dt.date:
    return day.replace(day=_calendar.monthrange(day.year, day.month)[1])


def months_after(day: dt.date, months: int) -> dt.date:
    """``day`` + ``months``; a month-end day stays at the month's end (30 Sep + 1 → 31 Oct)."""
    later = day + relativedelta(months=months)
    return month_end(later) if day == month_end(day) else later


def span_label(registration: Any, start: dt.date | None, end: dt.date | None) -> str:
    parts = [registration.display_number] if registration is not None else []
    if start and end:
        parts.append(f"{start.isoformat()} – {end.isoformat()}")
    return " · ".join(parts)


# ---- GST/HST and QST (T04) -----------------------------------------------------------------------

RETURN_TYPE = {"rt": DeadlineType.GST_HST_RETURN, "qst": DeadlineType.QST_RETURN}
PAYMENT_TYPE = {"rt": DeadlineType.GST_HST_PAYMENT, "qst": DeadlineType.QST_PAYMENT}
OBLIGATION_KIND = {"rt": "gst_hst", "qst": "qst"}


def _frequency_at(cycles: list[Any], day: dt.date) -> str:
    current = cycles[0].frequency if cycles else "quarterly"
    for cycle in cycles:
        if cycle.effective_from <= day:
            current = cycle.frequency
    return current


def _instalments(start: dt.date, end: dt.date) -> list[tuple[dt.date, dt.date, dt.date]]:
    """(quarter start, quarter end, nominal due) of an annual period — G-03a-T09's quarters, due
    one month after each quarter ends."""
    out: list[tuple[dt.date, dt.date, dt.date]] = []
    k = 0
    while True:
        q_start = start + relativedelta(months=3 * k)
        if q_start > end:
            return out
        q_end = min(start + relativedelta(months=3 * (k + 1)) - ONE_DAY, end)
        out.append((q_start, q_end, months_after(q_end, 1)))
        k += 1


def _sales_tax_amounts(ctx: Context) -> dict[tuple[str, str, int], Decimal]:
    """G-09 amounts by (kind, period id, instalment n — 0 for the period's balance)."""
    from numo9.taxpayments.models import TaxObligation

    found: dict[tuple[str, str, int], Decimal] = {}
    rows = TaxObligation.objects.filter(
        deleted_at__isnull=True, kind__in=list(OBLIGATION_KIND.values())
    ).values_list("kind", "source_ref", "details", "amount_due")
    for kind, source_ref, details, amount in rows:
        n = int((details or {}).get("instalment") or 0)
        found[(kind, source_ref, n)] = Decimal(amount)
    return found


def sales_tax(ctx: Context) -> list[Planned]:
    """GST/HST and QST returns, payments and annual instalments (module docstring)."""
    from numo9.orgsettings.models import TaxRegistration
    from numo9.tax.filing import due_dates
    from numo9.tax.filing_service import cycles_of, gaps, in_gap
    from numo9.tax.models import FilingPeriod, PeriodStatus

    planned: list[Planned] = []
    settings = ctx.settings
    structure = str(getattr(settings, "structure", "") or "")
    fye = (
        int(getattr(settings, "fye_month", 12) or 12),
        int(getattr(settings, "fye_day", 31) or 31),
    )
    amounts = _sales_tax_amounts(ctx)
    registrations = TaxRegistration.objects.filter(
        type__in=list(RETURN_TYPE), deleted_at__isnull=True
    ).order_by("pk")
    for registration in registrations:
        cycles = cycles_of(registration)
        stopped = gaps(registration)
        periods = FilingPeriod.objects.filter(registration=registration).order_by("start")
        for period in periods:
            done = period.status in (PeriodStatus.FILED, PeriodStatus.PAID)
            if period.end < ctx.window_start and done:
                continue
            if in_gap(registration, period.start, stopped):
                continue  # G-03b: nothing while not registered
            frequency = period.frequency or _frequency_at(cycles, period.start)
            nominal_return, nominal_payment = due_dates(
                period.end, frequency, structure=structure, fye=fye, rolled=False
            )
            label = span_label(registration, period.start, period.end)
            common = {
                "registration": registration,
                "period": period.start,
                "label": label,
                "period_start": period.start,
                "period_end": period.end,
                "source_type": "tax.filingperiod",
                "source_ref": str(period.public_id),
            }
            facts = {"frequency": frequency, "kind": period.kind, "period_status": period.status}
            kind = OBLIGATION_KIND[registration.type]
            planned.append(
                ctx.plan(RETURN_TYPE[registration.type], nominal_return, details=facts, **common)
            )
            planned.append(
                ctx.plan(
                    PAYMENT_TYPE[registration.type],
                    nominal_payment,
                    amount=amounts.get((kind, str(period.public_id), 0)),
                    details=facts,
                    **common,
                )
            )
            if frequency != "annual":
                continue
            for n, (q_start, q_end, nominal) in enumerate(
                _instalments(period.start, period.end), start=1
            ):
                planned.append(
                    ctx.plan(
                        PAYMENT_TYPE[registration.type],
                        nominal,
                        registration=registration,
                        period=q_start,
                        suffix=f"i{n}",
                        label=span_label(registration, q_start, q_end),
                        period_start=q_start,
                        period_end=q_end,
                        amount=amounts.get((kind, str(period.public_id), n)),
                        source_type="tax.filingperiod",
                        source_ref=str(period.public_id),
                        details={**facts, "instalment": n},
                    )
                )
    return planned


# ---- payroll remittances (T05) ------------------------------------------------------------------


def payroll(ctx: Context) -> list[Planned]:
    """Payroll remittance deadlines (module docstring)."""
    from numo9.remittances.models import Remittance, RemitterProfile
    from numo9.remittances.schedule import BusinessDays, periods

    planned: dict[str, Planned] = {}
    type_ = DeadlineType.PAYROLL_REMITTANCE
    horizon = ctx.today + relativedelta(months=PAYROLL_HORIZON_MONTHS)
    remittances = list(
        Remittance.objects.filter(deleted_at__isnull=True)
        .select_related("registration")
        .order_by("period_start", "agency")
    )
    for row in remittances:
        if row.status == "paid" and row.period_end < ctx.window_start:
            continue
        suffix = "rq" if row.agency == "rq" else ""
        item = ctx.plan(
            type_,
            row.nominal_due_date,
            registration=row.registration,
            period=row.period_start,
            suffix=suffix,
            label=span_label(row.registration, row.period_start, row.period_end),
            period_start=row.period_start,
            period_end=row.period_end,
            amount=Decimal(row.amount),
            source_type="remittances.remittance",
            source_ref=str(row.public_id),
            details={
                "remitter_type": row.remitter_type,
                "agency": row.agency,
                "remittance_status": row.status,
            },
        )
        planned[item.natural_key] = item
    days = BusinessDays()
    profiles = RemitterProfile.objects.filter(deleted_at__isnull=True).select_related(
        "registration"
    )
    for profile in profiles:
        start = max(profile.effective_from, ctx.today)
        end = min(profile.effective_to or horizon, horizon)
        if end < start:
            continue
        for period in periods(profile.remitter_type, start, end, days):
            if period.end < ctx.today or period.start < profile.effective_from:
                continue  # the past comes from the remittances; a period cut by the profile start
            key_item = ctx.plan(
                type_,
                period.nominal_due,
                registration=profile.registration,
                period=period.start,
                label=span_label(profile.registration, period.start, period.end),
                period_start=period.start,
                period_end=period.end,
                source_type="remittances.remitterprofile",
                source_ref=str(profile.public_id),
                details={"remitter_type": profile.remitter_type, "agency": "cra"},
            )
            planned.setdefault(key_item.natural_key, key_item)  # a computed remittance wins
    return list(planned.values())


#: Every generator, in order (T05 … T07 add theirs).
GENERATORS: dict[str, Callable[[Context], list[Planned]]] = {
    "sales_tax": sales_tax,
    "payroll": payroll,
}


def plan_all(ctx: Context, only: list[str] | None = None) -> list[Planned]:
    """Every generator's rows for the organisation (inside its ``org_context``)."""
    rows: list[Planned] = []
    for name, generator in GENERATORS.items():
        if only is None or name in only:
            rows.extend(generator(ctx))
    return rows
