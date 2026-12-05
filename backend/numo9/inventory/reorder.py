"""Low-stock alerts (H-07-T03): the evaluator, its on-commit hook and the nightly job.

``evaluate(organisation, pairs)`` — for each (item id, location id): the live reorder rule there
(``ReorderRule``) and the stock level; the rule's compared quantity (on hand, or available = on
hand − reserved) **below** a reorder point above zero opens a ``LowStockAlert`` (with that
quantity and the point) unless one is already open — **one open alert per item × location**
(partial unique index; a concurrent evaluation's insert is ignored); otherwise (back at or above
the point, point zero, no rule) the open alert is resolved. Returns the counts opened / resolved.

**On commit** — ``StockLevelService.apply_many`` (the one way on hand changes, H-03-T05) tells its
observers which item × location pairs changed; ``on_level_change`` schedules ``evaluate`` for
them with ``transaction.on_commit(robust=True)``: every receipt, issue, adjustment, transfer and
reversal is evaluated once its transaction commits (never on a rolled-back change, and an
evaluation failure never fails the stock change — it is logged and the nightly run catches up).
Saving or removing a rule evaluates its pair too (``rule_changed``).

**Nightly** — the platform job ``numo9.inventory.low_stock_alerts`` (``tasks.py``, beat) runs
``nightly()``: per organisation with rules or open alerts, ``evaluate_all`` (every rule and every
open alert: reserved quantities and rules changed without a movement are caught) then ``digest``:
one notification (category reminders) to the people who keep the books naming how many items
went below their reorder point since the last digest, linking to the reorder suggestions — the
plan's "digest notification" against alert spam. Each alert is named once (``notified_at``).
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal
from typing import Any

import structlog
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text
from numo9.tenancy.context import org_context

from .models import AlertBasis, AlertStatus, LowStockAlert, ReorderRule, StockLevel

log = structlog.get_logger("numo9.inventory.reorder")

JOB = "numo9.inventory.low_stock_alerts"
DIGEST = "inventory.stock.low"
ZERO = Decimal(0)

register_event(DIGEST, NotificationCategory.REMINDERS, title_key="notifications.inventory.low")
register_text(
    "notifications.inventory.low",
    _("%(count)s items are below their reorder point"),
    _(
        "Since the last check %(count)s items went below their reorder point (%(items)s). Review "
        "the reorder suggestions to order them."
    ),
)

Pair = tuple[int, int]


def compared_qty(level: StockLevel | None, basis: str) -> Decimal:
    """What a rule compares: on hand, or available (on hand − reserved)."""
    if level is None:
        return ZERO
    if basis == AlertBasis.AVAILABLE:
        return Decimal(level.qty_on_hand) - Decimal(level.qty_reserved)
    return Decimal(level.qty_on_hand)


def _open(item_id: int, location_id: int, rule: ReorderRule, qty: Decimal) -> bool:
    try:
        with transaction.atomic():
            LowStockAlert._base_manager.create(
                organisation_id=rule.organisation_id,
                item_id=item_id,
                location_id=location_id,
                rule=rule,
                qty=qty,
                reorder_point=rule.reorder_point,
                basis=rule.alert_on,
            )
    except IntegrityError:  # opened by a concurrent evaluation: one open alert per pair
        return False
    return True


def _resolve(organisation: Any, pairs: Iterable[Pair]) -> int:
    wanted = list(pairs)
    if not wanted:
        return 0
    match = Q()
    for item_id, location_id in wanted:
        match |= Q(item_id=item_id, location_id=location_id)
    return int(
        LowStockAlert._base_manager.filter(
            match, organisation_id=organisation.pk, status=AlertStatus.OPEN
        ).update(status=AlertStatus.RESOLVED, resolved_at=timezone.now())
    )


def evaluate(organisation: Any, pairs: Iterable[Pair]) -> dict[str, int]:
    """Open or resolve the alerts of ``pairs`` (module docstring)."""
    wanted = sorted({(int(i), int(loc)) for i, loc in pairs})
    counts = {"opened": 0, "resolved": 0}
    if not wanted:
        return counts
    items = {i for i, _loc in wanted}
    with org_context(organisation), transaction.atomic():
        rules = {
            (r.item_id, r.location_id): r
            for r in ReorderRule._base_manager.filter(
                organisation_id=organisation.pk, item_id__in=items, deleted_at__isnull=True
            )
        }
        levels = {
            (lvl.item_id, lvl.location_id): lvl
            for lvl in StockLevel._base_manager.filter(
                organisation_id=organisation.pk, item_id__in=items
            )
        }
        open_now = set(
            LowStockAlert._base_manager.filter(
                organisation_id=organisation.pk, item_id__in=items, status=AlertStatus.OPEN
            ).values_list("item_id", "location_id")
        )
        clear: list[Pair] = []
        for pair in wanted:
            rule = rules.get(pair)
            low = (
                rule is not None
                and rule.alerts
                and compared_qty(levels.get(pair), rule.alert_on) < Decimal(rule.reorder_point)
            )
            if low and pair not in open_now:
                assert rule is not None  # noqa: S101 — low implies a rule
                if _open(*pair, rule, compared_qty(levels.get(pair), rule.alert_on)):
                    counts["opened"] += 1
            elif not low and pair in open_now:
                clear.append(pair)
        counts["resolved"] = _resolve(organisation, clear)
    return counts


def _safe_evaluate(organisation: Any, pairs: list[Pair]) -> None:
    try:
        evaluate(organisation, pairs)
    except Exception:  # the stock change committed; the nightly run catches up
        log.exception(
            "inventory.low_stock.evaluate_failed",
            organisation=str(getattr(organisation, "public_id", "")),
        )


def on_level_change(organisation: Any, pairs: Iterable[Pair]) -> None:
    """The stock level observer: evaluate the changed pairs once the transaction commits."""
    wanted = sorted(set(pairs))
    if wanted:
        transaction.on_commit(lambda: _safe_evaluate(organisation, wanted), robust=True)


def rule_changed(rule: ReorderRule) -> None:
    """A rule was saved or removed: evaluate its pair once committed."""
    on_level_change(rule.organisation, [(int(rule.item_id), int(rule.location_id))])


def evaluate_all(organisation: Any) -> dict[str, int]:
    """Every live rule and every open alert of the organisation (the nightly run)."""
    with org_context(organisation):
        pairs = set(
            ReorderRule._base_manager.filter(
                organisation_id=organisation.pk, deleted_at__isnull=True
            ).values_list("item_id", "location_id")
        ) | set(
            LowStockAlert._base_manager.filter(
                organisation_id=organisation.pk, status=AlertStatus.OPEN
            ).values_list("item_id", "location_id")
        )
    return evaluate(organisation, pairs)


def _recipients(organisation: Any) -> list[Any]:
    from numo9.finance.alerts import accountants

    return accountants(organisation)


def digest(organisation: Any) -> int:
    """One notification naming the open alerts not yet notified; returns how many it named."""
    from numo9.notifications.services import notify

    from .stock import item_label

    with org_context(organisation), transaction.atomic():
        fresh = list(
            LowStockAlert._base_manager.select_for_update(of=("self",))
            .filter(
                organisation_id=organisation.pk,
                status=AlertStatus.OPEN,
                notified_at__isnull=True,
            )
            .select_related("item")
            .order_by("item__code", "pk")
        )
        if not fresh:
            return 0
        people = _recipients(organisation)
        if people:
            labels = sorted({item_label(alert.item) for alert in fresh})
            shown = ", ".join(labels[:5]) + ("…" if len(labels) > 5 else "")
            notify(
                DIGEST,
                people,
                organisation=organisation,
                params={"count": len(labels), "items": shown},
                link=f"/o/{organisation.public_id}/inventory/reorder",
            )
        LowStockAlert._base_manager.filter(pk__in=[a.pk for a in fresh]).update(
            notified_at=timezone.now()
        )
        return len(fresh)


def nightly() -> dict[str, int]:
    """Every organisation with reorder rules or open alerts: evaluate, then the digest."""
    from numo9.tenancy.models import Organisation

    ids = set(
        ReorderRule._base_manager.filter(deleted_at__isnull=True)
        .values_list("organisation_id", flat=True)
        .distinct()
    ) | set(
        LowStockAlert._base_manager.filter(status=AlertStatus.OPEN)
        .values_list("organisation_id", flat=True)
        .distinct()
    )
    totals = {"organisations": 0, "opened": 0, "resolved": 0, "notified": 0}
    for organisation in Organisation.objects.filter(pk__in=ids).order_by("pk"):
        counts = evaluate_all(organisation)
        totals["organisations"] += 1
        totals["opened"] += counts["opened"]
        totals["resolved"] += counts["resolved"]
        totals["notified"] += digest(organisation)
        _auto_draft(organisation)  # H-11: only with the auto-draft setting on
    return totals


def _auto_draft(organisation: Any) -> int:
    """H-11: draft POs from the suggestions when the organisation's auto-draft setting is on
    (``eoq.auto_draft``; drafts only). A failure is logged and never stops the nightly run."""
    from .eoq import auto_draft

    try:
        made = len(auto_draft(organisation))
        if made:
            log.info(
                "inventory.reorder.auto_drafted",
                organisation=str(getattr(organisation, "public_id", "")),
                orders=made,
            )
        return made
    except Exception:  # noqa: BLE001 — one organisation's refusal never stops the others
        log.exception(
            "inventory.reorder.auto_draft_failed",
            organisation=str(getattr(organisation, "public_id", "")),
        )
        return 0
