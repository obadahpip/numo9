"""Weekly reorder digest (H-11-T16, A-07 notifications).

``weekly(today=None)`` — the platform job ``numo9.inventory.reorder_digest`` (beat, Mondays): for
every organisation with live reorder rules whose EOQ settings keep the digest on (default), the
reorder suggestions (H-07, with the EOQ engine) still to order — quantity above zero — are counted;
when there are any, **one notification** (category reminders; in-app and email per each person's
preferences, A-07) goes to the people who keep the books, with the count, the first items, how
many use the EOQ and a link to the reorder suggestions. Once per organisation and ISO week
(``EoqSettings.last_digest_on``): a re-run the same week sends nothing. Returns totals.

The H-07 nightly digest names items *newly* below their point (alert spam guard); this weekly one
is the standing to-do list, with the EOQ quantities.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import structlog
from django.db import transaction
from django.utils.translation import gettext_lazy as _

from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text
from numo9.tenancy.context import org_context

log = structlog.get_logger("numo9.inventory.eoq_digest")

JOB = "numo9.inventory.reorder_digest"
EVENT = "inventory.reorder.digest"
SHOWN = 5

register_event(EVENT, NotificationCategory.REMINDERS, title_key="notifications.inventory.reorder")
register_text(
    "notifications.inventory.reorder",
    _("Reorder digest: %(count)s items to order"),
    _(
        "%(count)s items are below their reorder point and still need ordering (%(items)s); "
        "%(eoq)s use the economic order quantity. Open the reorder suggestions to create the "
        "purchase orders."
    ),
)


def _week(day: dt.date) -> tuple[int, int]:
    year, week, _weekday = day.isocalendar()
    return year, week


def digest(organisation: Any, *, today: dt.date | None = None) -> int:
    """The organisation's weekly digest; returns how many items it named (0: nothing sent)."""
    from numo9.finance.alerts import accountants
    from numo9.notifications.services import notify

    from .eoq_derive import settings_of, today_of
    from .eoq_models import EoqSettings
    from .stock import item_label
    from .suggestions import suggest

    day = today or today_of(organisation)
    settings = settings_of(organisation)
    if not settings.digest_enabled:
        return 0
    if settings.last_digest_on is not None and _week(settings.last_digest_on) == _week(day):
        return 0
    to_order = [s for s in suggest(organisation) if s.qty > 0]
    with org_context(organisation), transaction.atomic():
        locked = EoqSettings._base_manager.select_for_update().get(pk=settings.pk)
        if locked.last_digest_on is not None and _week(locked.last_digest_on) == _week(day):
            return 0
        if to_order:
            people = accountants(organisation)
            labels = sorted({item_label(s.item) for s in to_order})
            shown = ", ".join(labels[:SHOWN]) + ("…" if len(labels) > SHOWN else "")
            if people:
                notify(
                    EVENT,
                    people,
                    organisation=organisation,
                    params={
                        "count": len(labels),
                        "items": shown,
                        "eoq": sum(1 for s in to_order if s.eoq_status == "used"),
                    },
                    link=f"/o/{organisation.public_id}/inventory/reorder",
                )
        locked.last_digest_on = day
        locked.save(update_fields=["last_digest_on", "updated_at"])
    return len({s.item.pk for s in to_order})


def weekly(today: dt.date | None = None) -> dict[str, int]:
    """Every organisation with live reorder rules (module docstring)."""
    from numo9.tenancy.models import Organisation

    from .models import ReorderRule

    ids = (
        ReorderRule._base_manager.filter(deleted_at__isnull=True)
        .values_list("organisation_id", flat=True)
        .distinct()
    )
    totals = {"organisations": 0, "sent": 0, "items": 0}
    for organisation in Organisation.objects.filter(pk__in=ids).order_by("pk"):
        totals["organisations"] += 1
        try:
            named = digest(organisation, today=today)
        except Exception:  # noqa: BLE001 — one organisation's failure never stops the others
            log.exception(
                "inventory.reorder_digest.failed",
                organisation=str(getattr(organisation, "public_id", "")),
            )
            continue
        if named:
            totals["sent"] += 1
            totals["items"] += named
    return totals


__all__ = ["EVENT", "JOB", "digest", "weekly"]
