"""Costing settings of an organisation (H-05-T03, ADR-0011 §1).

- ``regime_on(organisation, day)`` — the setting in force on ``day``: method, scope and the date
  it started (``Regime``); moving average, organisation-wide, from the start when the organisation
  never chose one.
- ``regimes(organisation)`` — every setting, oldest first (the first one implicit).
- ``change_costing(organisation, method=, per_location=, effective_from=, user=)`` — schedule a
  change. The **change-guard**: the date must be the first day of a fiscal year (the
  organisation's year end, A-05), there must be no stock movement dated on or after it (those were
  costed under the setting in force), and it must not be locked. A change on a date that already
  has a row replaces that row (a scheduled change edited); a change that changes nothing is
  refused. Every change is audited (``CostingSettings`` is an audited model).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import CostingMethod, CostingSettings, InventoryError, StockMovement


@dataclass(frozen=True)
class Regime:
    """The costing in force over a span of dates: ``start`` is None for the implicit first one."""

    method: str
    per_location: bool
    start: dt.date | None = None
    settings_id: int | None = None

    @property
    def is_fifo(self) -> bool:
        return self.method == CostingMethod.FIFO

    def scope(self, item_id: int, location_id: int) -> tuple[int, int | None]:
        """The pool a movement is costed in: (item, location) or (item, None)."""
        return (int(item_id), int(location_id) if self.per_location else None)


DEFAULT = Regime(CostingMethod.AVERAGE, False)


def regimes(organisation: Any) -> list[Regime]:
    rows = CostingSettings._base_manager.filter(
        organisation_id=organisation.pk, deleted_at__isnull=True
    ).order_by("effective_from")
    found = [Regime(r.method, r.per_location, r.effective_from, r.pk) for r in rows]
    if not found or found[0].start is not None:
        found.insert(0, DEFAULT)
    return found


def regime_on(organisation: Any, day: dt.date) -> Regime:
    current = DEFAULT
    for regime in regimes(organisation):
        if regime.start is None or regime.start <= day:
            current = regime
    return current


def next_regime(organisation: Any, regime: Regime) -> Regime | None:
    """The setting that follows ``regime`` (its end is the day before that one starts)."""
    found = regimes(organisation)
    for index, candidate in enumerate(found):
        if candidate == regime:
            return found[index + 1] if index + 1 < len(found) else None
    return None


def fiscal_year_start(organisation: Any, day: dt.date) -> dt.date:
    from numo9.orgsettings.fiscal import fiscal_year
    from numo9.orgsettings.service import get_settings

    return fiscal_year(get_settings(organisation), day)[0]


def _date_label(day: dt.date) -> str:
    return f"{day.day} {day.strftime('%b %Y')}"


def change_costing(
    organisation: Any,
    *,
    method: str,
    per_location: bool,
    effective_from: dt.date,
    user: Any = None,
) -> CostingSettings:
    """Schedule a costing change (module docstring); returns the saved setting."""
    from numo9.orgsettings.locks import check_lock
    from numo9.orgsettings.models import LockModule

    if method not in CostingMethod.values:
        raise InventoryError.on(
            "method", _("Choose moving average or FIFO."), "inventory.costing.method"
        )
    with org_context(organisation), transaction.atomic():
        start = fiscal_year_start(organisation, effective_from)
        if effective_from != start:
            from numo9.orgsettings.fiscal import fiscal_year
            from numo9.orgsettings.service import get_settings

            following = fiscal_year(get_settings(organisation), effective_from)[1] + dt.timedelta(
                days=1
            )
            raise InventoryError.on(
                "effective_from",
                _(
                    "Costing changes take effect on the first day of a fiscal year: choose "
                    "%(next)s (or another fiscal-year start) instead of %(date)s."
                )
                % {"next": _date_label(following), "date": _date_label(effective_from)},
                "inventory.costing.fiscal_year_start",
            )
        latest = (
            StockMovement._base_manager.filter(
                organisation_id=organisation.pk, date__gte=effective_from
            )
            .order_by("-date")
            .values_list("date", flat=True)
            .first()
        )
        if latest is not None:
            raise InventoryError.on(
                "effective_from",
                _(
                    "Stock movements are already dated %(latest)s, on or after %(date)s: they were "
                    "costed with the current method. Choose a fiscal-year start after "
                    "%(latest)s."
                )
                % {"latest": _date_label(latest), "date": _date_label(effective_from)},
                "inventory.costing.movements_after",
            )
        violation = check_lock(organisation, LockModule.GL, effective_from, user)
        if violation is not None:
            raise InventoryError.on(
                "effective_from",
                _("%(date)s is in a locked period: choose a later fiscal-year start.")
                % {"date": _date_label(effective_from)},
                "inventory.costing.locked",
            )
        existing = (
            CostingSettings._base_manager.select_for_update()
            .filter(
                organisation_id=organisation.pk,
                effective_from=effective_from,
                deleted_at__isnull=True,
            )
            .first()
        )
        before = regime_on(organisation, effective_from - dt.timedelta(days=1))
        if existing is None and (before.method, before.per_location) == (method, per_location):
            raise InventoryError.on(
                "method",
                _("This is already the costing in force on %(date)s: nothing to change.")
                % {"date": _date_label(effective_from)},
                "inventory.costing.unchanged",
            )
        row = existing or CostingSettings(organisation=organisation, effective_from=effective_from)
        row.method = method
        row.per_location = bool(per_location)
        if row.pk is None and getattr(user, "is_authenticated", False):
            row.created_by = user
        row.save()
        return row
