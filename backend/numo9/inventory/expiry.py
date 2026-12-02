"""Batch expiry alerts (H-06-T09, A-07 notifications, A-08 jobs).

The daily platform job ``numo9.inventory.expiry_alerts`` (``tasks.py``, beat) runs
``alert_all()``: every organisation with batches in stock that have an expiry date is run on its
own date (A-05 ``local_date``) by ``alert_expiring(organisation, today)``:

- a batch with stock (Σ ``BatchLevel`` > 0) whose expiry date is within the organisation's
  ``TrackingSettings.expiry_alert_days`` (default 30) — today included — sends
  ``inventory.batch.expiring``; once its expiry date has passed, ``inventory.batch.expired``;
- each alert goes **once per expiry date** (``Batch.alerted_state`` / ``alerted_for``): running
  the job twice the same day sends nothing new; a batch whose expiry date changes starts again;
  a batch without stock is not reported;
- the alert goes to the people who keep the books (owners, admins, accountant delegates and the
  assigned practice's accountants — ``numo9.finance.alerts.accountants``), in the app and by
  email per their preferences (category reminders), with a link to the item's Batches/Serials
  tab.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text
from numo9.tenancy.context import org_context

from .models import Batch, BatchLevel

JOB = "numo9.inventory.expiry_alerts"
EXPIRING = "inventory.batch.expiring"
EXPIRED = "inventory.batch.expired"

register_event(
    EXPIRING, NotificationCategory.REMINDERS, title_key="notifications.inventory.expiring"
)
register_event(EXPIRED, NotificationCategory.REMINDERS, title_key="notifications.inventory.expired")
register_text(
    "notifications.inventory.expiring",
    _("Batch %(batch)s of %(item)s expires %(date)s"),
    _("%(qty)s in stock expire on %(date)s (in %(days)s days). Sell or use them first."),
)
register_text(
    "notifications.inventory.expired",
    _("Batch %(batch)s of %(item)s has expired"),
    _("%(qty)s in stock expired on %(date)s. Write them off or move them to quarantine."),
)


def _recipients(organisation: Any) -> list[Any]:
    from numo9.finance.alerts import accountants

    return accountants(organisation)


def _link(batch: Batch) -> str:
    return (
        f"/o/{batch.organisation.public_id}/inventory/items/{batch.item.public_id}/tracking"
        f"?batch={batch.public_id}"
    )


def due(organisation: Any, today: dt.date) -> list[tuple[Batch, str, Decimal]]:
    """The batches due an alert today: (batch, state, quantity in stock)."""
    from .fefo import tracking_settings

    days = int(tracking_settings(organisation).expiry_alert_days)
    horizon = today + dt.timedelta(days=days)
    held = dict(
        BatchLevel._base_manager.filter(
            organisation_id=organisation.pk,
            batch__expiry_date__isnull=False,
            batch__expiry_date__lte=horizon,
        )
        .values_list("batch_id")
        .annotate(total=Sum("qty"))
        .values_list("batch_id", "total")
    )
    found: list[tuple[Batch, str, Decimal]] = []
    for batch in (
        Batch._base_manager.filter(pk__in=[pk for pk, qty in held.items() if qty and qty > 0])
        .select_related("item", "organisation")
        .order_by("expiry_date", "pk")
    ):
        assert batch.expiry_date is not None  # noqa: S101 — filtered above
        state = "expired" if batch.expiry_date < today else "expiring"
        if batch.alerted_state == state and batch.alerted_for == batch.expiry_date:
            continue
        found.append((batch, state, Decimal(held[batch.pk])))
    return found


def alert_expiring(organisation: Any, today: dt.date) -> dict[str, int]:
    """Send the alerts due today (module docstring); counts per state."""
    from numo9.notifications.services import notify

    from .stock import item_label

    counts = {"expiring": 0, "expired": 0}
    with org_context(organisation):
        people = _recipients(organisation)
        for batch, state, qty in due(organisation, today):
            assert batch.expiry_date is not None  # noqa: S101 — due() keeps dated batches
            if people:
                notify(
                    EXPIRED if state == "expired" else EXPIRING,
                    people,
                    organisation=organisation,
                    params={
                        "batch": batch.number,
                        "item": item_label(batch.item),
                        "date": batch.expiry_date.isoformat(),
                        "days": (batch.expiry_date - today).days,
                        "qty": f"{qty.normalize():f}",
                    },
                    link=_link(batch),
                )
            Batch._base_manager.filter(pk=batch.pk).update(
                alerted_state=state, alerted_for=batch.expiry_date
            )
            counts[state] += 1
    return counts


def alert_all(now: Any = None) -> dict[str, int]:
    """Every organisation with dated batches in stock, on its own date (the daily job)."""
    from numo9.orgsettings.locks import local_date
    from numo9.tenancy.models import Organisation

    now = now or timezone.now()
    ids = (
        BatchLevel._base_manager.filter(qty__gt=0, batch__expiry_date__isnull=False)
        .values_list("organisation_id", flat=True)
        .distinct()
    )
    totals = {"organisations": 0, "expiring": 0, "expired": 0}
    for organisation in Organisation.objects.filter(pk__in=list(ids)).order_by("pk"):
        counts = alert_expiring(organisation, local_date(organisation, now))
        totals["organisations"] += 1
        totals["expiring"] += counts["expiring"]
        totals["expired"] += counts["expired"]
    return totals
