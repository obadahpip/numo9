"""The portal's home (O-05-T04): "What needs you" plus four KPI tiles and the mini-calendar.

``home(organisation, user, today)``:

- ``feed`` — ``feed.action_feed`` (O-05-T03);
- ``kpis`` — ``cash`` (the K-05 "Bank & cash" total: cash under the organisation's cash
  definition), ``owed_to_you`` (aged receivables total and overdue), ``to_pay`` (aged payables
  total and overdue), ``next_deadline`` (the first deadline not filed or paid from today). Each
  tile is the K-05 widget's own figure (``dashboard.data`` / ``deadlines.widget``: the widget
  equals its report) and carries the widget's state: ``available``, ``gated`` (the package lacks
  the product — the tile names it, never an error) or ``forbidden`` (the person's role doesn't
  open it — no figure);
- ``calendar`` — the O-04 mini-calendar's data (``deadline_calendar``) when available, else
  ``None``;
- ``counts`` — the navigation badges: ``approvals`` (what the person may approve now) and
  ``messages`` (unread messages of the organisation's threads, O-05-T10).

Every figure is read in the organisation's context: another organisation's data is never read.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from numo9.dashboard.api import widget_state
from numo9.dashboard.widgets import CORE, LIBRARY
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .feed import action_feed

#: tile key → (K-05 widget key, figure reader)
TILES: tuple[tuple[str, str], ...] = (
    ("cash", "bank_cash"),
    ("owed_to_you", "invoices_owed"),
    ("to_pay", "bills_to_pay"),
    ("next_deadline", "deadline_calendar"),
)


def _gate(widget_key: str) -> dict[str, Any]:
    from numo9.catalogue.drf import packages_with, product_of
    from numo9.catalogue.texts import product_name

    feature = LIBRARY[widget_key].feature
    if feature == CORE:
        return {}
    product = product_of(feature)
    return {
        "product": product,
        "product_name": product_name(product),
        "packages": packages_with(product),
    }


def _figures(key: str, organisation: Organisation, today: dt.date) -> dict[str, Any]:
    from numo9.dashboard import data

    if key == "cash":
        cash = data.bank_cash(organisation, today)
        return {"amount": cash["total"], "href": cash.get("href")}
    if key in ("owed_to_you", "to_pay"):
        side = "receivables" if key == "owed_to_you" else "payables"
        aged = data.aged(organisation, side, today)
        return {
            "amount": aged["total"],
            "overdue": aged["overdue"],
            "count": aged["open_count"],
            "href": aged["href"],
        }
    from numo9.deadlines.widget import deadline_calendar

    upcoming = deadline_calendar(organisation, today)["next"]
    if not upcoming:
        return {"deadline": None, "href": f"/portal/{organisation.public_id}/home#deadlines"}
    first = upcoming[0]
    return {
        "deadline": {
            "id": first["id"],
            "type": first["type"],
            "label": first["label"],
            "due_date": first["due_date"],
            "status": first["status"],
            "amount": first.get("amount"),
        },
        "href": f"/portal/{organisation.public_id}/home#deadlines",
    }


def kpis(organisation: Organisation, user: Any, today: dt.date) -> list[dict[str, Any]]:
    tiles: list[dict[str, Any]] = []
    with org_context(organisation):
        for key, widget_key in TILES:
            state = widget_state(LIBRARY[widget_key], user, organisation)
            tile: dict[str, Any] = {"key": key, "state": state}
            if state == "available":
                tile.update(_figures(key, organisation, today))
            elif state == "gated":
                tile.update(_gate(widget_key))
            tiles.append(tile)
    return tiles


def calendar(organisation: Organisation, user: Any, today: dt.date) -> dict[str, Any] | None:
    from numo9.deadlines.widget import KEY, deadline_calendar

    if widget_state(LIBRARY[KEY], user, organisation) != "available":
        return None
    with org_context(organisation):
        return deadline_calendar(organisation, today)


def unread_messages(organisation: Organisation, user: Any) -> int:
    from numo9.catalogue.entitlements import get_resolver

    from .messages import unread
    from .models import PortalThread

    if not get_resolver().allows(organisation, "portal.messages.read"):
        return 0
    with org_context(organisation):
        threads = list(PortalThread.objects.filter(deleted_at__isnull=True))
    return sum(unread(thread, user) for thread in threads)


def home(organisation: Organisation, user: Any, today: dt.date) -> dict[str, Any]:
    feed = action_feed(organisation, user, today)
    approvals = sum(1 for i in feed["items"] if i["action"] == "approve" and i["can_act"])
    return {
        "as_of": today.isoformat(),
        "feed": feed,
        "kpis": kpis(organisation, user, today),
        "calendar": calendar(organisation, user, today),
        "counts": {"approvals": approvals, "messages": unread_messages(organisation, user)},
    }
