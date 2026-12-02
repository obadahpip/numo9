"""The QST registration on the filing-cycle engine (G-04-T02).

A Quebec registrant's QST number (``TaxRegistration.type = qst``) files its own returns with
Revenu Québec: it is a filing registration of the engine exactly like the GST/HST (RT) program
account (``FILING_TYPES``, G-03a-T03), with **its own** filing cycles (``FilingCycle``) and
periods (``FilingPeriod``). Nothing is shared with the RT registration but the organisation's
financial year end (the anchor of quarterly and annual periods):

- the QST frequency is independent of the GST/HST frequency (monthly QST with quarterly GST is
  common) — created with the registration (``registrations.create_registration``, frequency
  annual when none is given) and switched on its own timeline (``filing_service``);
- a QST registration starting mid-year starts with a stub period; stopping and restarting it
  (G-03b) never touches the GST/HST periods, and filing a period of one locks only that one;
- QST due dates follow the same Revenu Québec deadlines and roll on federal **and Quebec**
  holidays (``holidays.jurisdictions_for``);
- each QST period's return uses the FPZ-500 edition in force on its last day
  (``return_forms.form_for_period``, G-04-T01).

``qst_registration(organisation, day)`` — the organisation's QST registration in force on
``day`` (the latest one when ``day`` is None; None for an organisation outside Quebec, whose QST
screens are hidden, never gated). ``qst_period_for(organisation, day)`` — the QST filing period
a document dated ``day`` belongs to (``filing_service.period_for``), None when no QST
registration covers the day. ``qst_periods(organisation, start, end)`` — the QST periods
overlapping the dates.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.db.models import Q

QST = "qst"


def _registrations(organisation: Any) -> Any:
    from numo9.orgsettings.models import TaxRegistration

    return TaxRegistration._base_manager.filter(
        organisation=organisation, type=QST, deleted_at__isnull=True
    ).exclude(effective_from__isnull=True)


def qst_registration(organisation: Any, day: dt.date | None = None) -> Any:
    """The QST registration in force on ``day`` (module docstring)."""
    from numo9.tenancy.context import org_context

    with org_context(organisation):
        rows = _registrations(organisation)
        if day is not None:
            rows = rows.filter(effective_from__lte=day).filter(
                Q(effective_to__isnull=True) | Q(effective_to__gte=day)
            )
        return rows.order_by("-effective_from").first()


def qst_period_for(organisation: Any, day: dt.date, *, today: dt.date | None = None) -> Any:
    """The QST filing period of a document dated ``day`` (None without a QST registration)."""
    from .filing_service import period_for

    registration = qst_registration(organisation, day)
    if registration is None:
        return None
    return period_for(registration, day, today=today)


def qst_periods(organisation: Any, start: dt.date, end: dt.date) -> list[Any]:
    """The QST filing periods overlapping ``start``…``end``, in date order."""
    from numo9.tenancy.context import org_context

    from .models import FilingPeriod

    with org_context(organisation):
        return list(
            FilingPeriod.objects.filter(
                registration__in=_registrations(organisation), start__lte=end, end__gte=start
            ).order_by("start")
        )
