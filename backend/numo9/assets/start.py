"""The register's start date (I-01-T08): Fixed assets opens with no setup step.

In Xero the fixed-asset module is blocked behind a "set a start date" wall. Numo9 never asks:
the register's start date — the first day amortization and CCA are worked out in Numo9, and the
day before which an asset's history is brought in as opening accumulated amortization — is
**derived**:

1. the organisation's **conversion date** (C-05, ``ConversionSession.conversion_date``) when it
   has a conversion: balances before that day came in with the conversion, so assets bought
   before it carry their opening accumulated amortization (``FixedAsset.opening_accum_dep``);
2. otherwise the **first day of the fiscal year** in which the organisation was created (its
   year end, A-05): a new business has no earlier history to bring in.

``register_start(organisation)`` answers ``RegisterStart(date, source)``; ``register_state``
adds what the register screen needs on first open — ``setup_required`` is always ``False``
(gap #34: the module is usable immediately). Nothing is stored, so a conversion started later
moves the start date with it; I-02's depreciation runs read the same function.
"""

from __future__ import annotations

import datetime as dt
import zoneinfo
from dataclasses import dataclass
from typing import Any, Literal

StartSource = Literal["conversion", "fiscal_year"]


@dataclass(frozen=True)
class RegisterStart:
    """The register's start date and where it comes from."""

    date: dt.date
    source: StartSource


def _created_on(organisation: Any) -> dt.date:
    created: dt.datetime | None = getattr(organisation, "created_at", None)
    if created is None:
        return dt.date.today()
    try:
        zone = zoneinfo.ZoneInfo(organisation.time_zone or "America/Toronto")
    except (zoneinfo.ZoneInfoNotFoundError, ValueError, TypeError):
        zone = zoneinfo.ZoneInfo("America/Toronto")
    return created.astimezone(zone).date()


def register_start(organisation: Any) -> RegisterStart:
    """The conversion date (C-05) if the organisation has a conversion, else the first day of
    the fiscal year it was created in (module docstring)."""
    from numo9.conversion.services import current_session
    from numo9.ledger.period_close import fiscal_year_of

    session = current_session(organisation)
    if session is not None:
        return RegisterStart(session.conversion_date, "conversion")
    start, _end = fiscal_year_of(organisation, _created_on(organisation))
    return RegisterStart(start, "fiscal_year")


def bought_before_start(asset: Any, start: RegisterStart | dt.date) -> bool:
    """True when the asset was bought before the register's start date: its accumulated
    amortization up to then is entered as opening accumulated amortization (edge case "asset
    bought before conversion date")."""
    day = start.date if isinstance(start, RegisterStart) else start
    bought = asset.purchase_date or asset.in_service_date
    return bought is not None and bought < day


def register_state(organisation: Any) -> dict[str, Any]:
    """What the register screen reads when it opens: the start date and its source, and
    ``setup_required: False`` — there is no blocking setup screen."""
    start = register_start(organisation)
    return {
        "start_date": start.date.isoformat(),
        "start_source": start.source,
        "setup_required": False,
    }
