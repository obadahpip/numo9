"""Back-dated cost recalculation (H-05-T09, ADR-0011 §4–5).

A movement dated before a later movement of its costing scope (a back-dated receipt, issue,
adjustment or landed cost) changes what the later movements should have cost. ``MovementService``
notes it (``CostingSession.backdated``) and, once the movement is saved, calls
``after_backdated(organisation, {item: from_date}, user)``:

- an item with at most ``RECALC_INLINE_LIMIT`` movements on or after the date is recalculated
  **in the same transaction** (``recalculate``) — GL and valuation never disagree;
- beyond that the org job ``numo9.inventory.recalculate_costs`` does it after commit, with
  progress in the job tray (until it has run GL and valuation still agree: only the split between
  inventory and cost of goods sold waits).

``recalculate(organisation, item_id, from_date, user)`` replays the item (every setting in force
from the date on, in order: a correction in one setting changes the next one's opening) and, for
every movement dated on or after ``from_date`` whose expected effective cost differs from its
effective cost, posts a **correction** (``ledger_costing.post_corrections``) dated on the movement's
date — or on the **first open date** when that date is locked or in a closed period: locked periods
are never touched. Movements before ``from_date`` are never corrected. The cache (``ItemCost`` /
``CostLayer``) is rewritten from the replay. Deterministic and idempotent: replaying again finds
nothing to correct.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.jobs.queues import REPORTS
from numo9.jobs.runtime import org_job, report_progress, start_job
from numo9.tenancy.context import org_context

from .costing import strategy
from .costing_settings import regime_on, regimes
from .ledger_costing import Correction, post_corrections, replay_item
from .models import CostBasis, MovementType, StockMovement

#: Above this many movements of the item on or after the back-dated date, recalculate in a job.
RECALC_INLINE_LIMIT = 2000
JOB = "numo9.inventory.recalculate_costs"


def first_open_date(organisation: Any, day: dt.date) -> dt.date:
    """``day``, or the first date after it that is neither locked (GL) nor in a closed period."""
    from numo9.ledger.periods import closed_period
    from numo9.orgsettings.locks import check_lock
    from numo9.orgsettings.models import LockModule

    for _attempt in range(400):
        violation = check_lock(organisation, LockModule.GL, day)
        if violation is not None:
            day = max(day, violation.date) + dt.timedelta(days=1)
            continue
        period = closed_period(organisation, day)
        if period is not None:
            day = period.end + dt.timedelta(days=1)
            continue
        return day
    return day


def recalculate(
    organisation: Any, item_id: int, from_date: dt.date, user: Any = None
) -> list[StockMovement]:
    """Replay the item from the setting in force on ``from_date`` and correct every movement on
    or after it (module docstring); returns the corrections posted."""
    from numo9.items.models import Item

    posted: list[StockMovement] = []
    with org_context(organisation), transaction.atomic():
        item = Item._base_manager.select_for_update().get(pk=item_id)
        first = regime_on(organisation, from_date)
        settings = [r for r in regimes(organisation) if r == first or _later(r.start, first.start)]
        for regime in settings:
            replay = replay_item(organisation, item.pk, regime)
            todo: list[Correction] = []
            for movement in replay.movements:
                if movement.date < from_date or movement.type == MovementType.REVALUATION:
                    continue
                difference = replay.expected[movement.pk] - replay.actual[movement.pk]
                if difference == 0:
                    continue
                day = first_open_date(organisation, movement.date)
                cause = (
                    _("back-dated change of %(date)s") % {"date": from_date.isoformat()}
                    if day == movement.date
                    else _("back-dated change of %(date)s — %(locked)s is locked")
                    % {"date": from_date.isoformat(), "locked": movement.date.isoformat()}
                )
                movement.item = item
                todo.append(
                    Correction(movement, item, movement.location, difference, day, None, cause)
                )
            if todo:
                posted.extend(post_corrections(organisation, todo, user=user))
            chosen = strategy(regime.method)
            for (scope_item, location), state in replay.states.items():
                chosen.store(organisation, scope_item, location, regime.start, state)
    return posted


def _later(start: dt.date | None, than: dt.date | None) -> bool:
    return start is not None and (than is None or start > than)


def affected_count(organisation: Any, item_id: int, from_date: dt.date) -> int:
    return (
        StockMovement._base_manager.filter(
            organisation_id=organisation.pk, item_id=item_id, date__gte=from_date
        )
        .exclude(cost_basis=CostBasis.CORRECTION)
        .count()
    )


def after_backdated(organisation: Any, items: dict[int, dt.date], user: Any = None) -> None:
    """Recalculate each back-dated item inline, or in the job when its history is long."""
    for item_id, day in sorted(items.items()):
        if affected_count(organisation, item_id, day) <= RECALC_INLINE_LIMIT:
            recalculate(organisation, item_id, day, user)
            continue
        start_job(
            recalculate_costs,
            organisation=organisation,
            key=f"{item_id}:{day.isoformat()}:{StockMovement._base_manager.latest('pk').pk}",
            created_by=user if getattr(user, "is_authenticated", False) else None,
            items={str(item_id): day.isoformat()},
        )


@org_job(name=JOB, queue=REPORTS, max_retries=3)
def recalculate_costs(*, org_id: str, items: dict[str, str]) -> dict[str, Any]:
    """The recalculation job: ``items`` = {item id: from date (ISO)}; progress per item."""
    from numo9.tenancy.models import Organisation

    organisation = Organisation._base_manager.get(public_id=org_id)
    done, corrections, total = 0, Decimal(0), len(items)
    for item_id, day in sorted(items.items()):
        made = recalculate(organisation, int(item_id), dt.date.fromisoformat(day))
        corrections += sum((Decimal(m.total_cost) for m in made), Decimal(0))
        done += 1
        report_progress(done, total)
    return {"items": done, "corrections": str(corrections)}
