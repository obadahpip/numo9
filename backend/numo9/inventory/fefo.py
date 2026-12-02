"""First-expiry-first-out batch suggestion and the expired-batch rule (H-06-T07).

``suggest(item, location, qty, date)`` — which batches to take ``qty`` of an item from at a
location: the batches with stock there, **earliest expiry first** (no expiry date last, then the
earlier manufacture date, then the batch number), expired batches (expiry date before ``date``)
**skipped**; each row says what is there (``available``) and what to take (``take``), and
``shortfall`` is what the unexpired batches can't cover. ``pending`` are batch level changes
not yet saved (the movements of the same call). Used by the batch picker's "Suggest" (API,
H-06-T10) and by ``MovementService`` for batches going out without picks (an invoice line of a
batch item).

**Expired batches going out** (``expired_policy``, organisation setting ``TrackingSettings``):
an issue (sale, assembly) of a batch whose expiry date is before the movement's date **warns**
(default — ``Recorded.warnings`` and the API say so) or is **refused** (``block``,
``inventory.batch.expired``). Transfers and adjustments are never refused: writing expired stock
off (reason "Expiry") or moving it to quarantine must stay possible.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db.models import F

from .models import Batch, BatchLevel, ExpiredPolicy, TrackingSettings

ZERO = Decimal(0)


@dataclass(frozen=True)
class Suggestion:
    batch: Batch
    available: Decimal
    take: Decimal
    expiry_state: str


@dataclass
class Suggested:
    rows: list[Suggestion] = field(default_factory=list)
    shortfall: Decimal = ZERO
    #: Expired batches with stock at the location, skipped by the suggestion.
    expired: list[Suggestion] = field(default_factory=list)


def suggest(
    item: Any,
    location: Any,
    qty: Decimal,
    date: dt.date,
    *,
    pending: Mapping[tuple[int, int], Decimal] | None = None,
) -> Suggested:
    """See the module docstring."""
    pending = pending or {}
    levels = (
        BatchLevel._base_manager.filter(
            organisation_id=item.organisation_id, item_id=item.pk, location_id=location.pk
        )
        .select_related("batch")
        .order_by(
            F("batch__expiry_date").asc(nulls_last=True),
            F("batch__mfg_date").asc(nulls_last=True),
            "batch__number",
            "batch_id",
        )
    )
    found = Suggested()
    left = Decimal(qty)
    for level in levels:
        available = Decimal(level.qty) + pending.get((level.batch_id, location.pk), ZERO)
        if available <= 0:
            continue
        state = level.batch.expiry_state(date)
        if state == "expired":
            found.expired.append(Suggestion(level.batch, available, ZERO, state))
            continue
        take = min(available, left) if left > 0 else ZERO
        left -= take
        found.rows.append(Suggestion(level.batch, available, take, state))
    found.shortfall = max(left, ZERO)
    return found


def tracking_settings(organisation: Any) -> TrackingSettings:
    """The organisation's batch settings (defaults when it never chose: warn, 30 days)."""
    found = TrackingSettings._base_manager.filter(organisation_id=organisation.pk).first()
    return found if found is not None else TrackingSettings(organisation=organisation)


def expired_policy(organisation: Any) -> str:
    return str(tracking_settings(organisation).expired_policy or ExpiredPolicy.WARN)
