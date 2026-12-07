"""Practice home tile "Outstanding document requests" (O-03-T13, V-04 widget registry).

A count widget of the practice home (``numo9.workspace.dashboard``): the practice's document
requests that are sent and not yet complete, of the organisations in the dashboard's scope — "my
organisations" (``mine``: the member's assigned organisations, directly or through groups) or
every client the member may access (``all``, practice-wide roles). It counts with **the same
query** as the request list (``requests_api.visible_requests`` + ``outstanding`` + the ``mine``
scope), so its drill-down ``/p/<practice>/document-requests?outstanding=yes[&scope=mine]`` lists
exactly the requests counted.

- ``count`` — those requests; ``items`` — up to 20, earliest due first (request, organisation,
  due date, completion %);
- shown to members with ``practice.requests.view``.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext_lazy as _

KEY = "document_requests_outstanding"
ITEMS = 20


def rows(ctx: Any) -> Any:
    from numo9.workspace.dashboard import MINE

    from .requests_api import mine, outstanding, visible_requests

    found = outstanding(visible_requests(ctx.practice, ctx.user))
    if ctx.scope == MINE:
        found = found.filter(organisation_id__in=sorted(mine(ctx.practice, ctx.user)))
    return found.select_related("organisation", "practice").order_by("due_date", "pk")


def visible(ctx: Any) -> bool:
    from numo9.rbac.resolver import has_practice_perm

    return has_practice_perm(ctx.user, ctx.practice, "practice.requests.view")


def provider(ctx: Any) -> Any:
    from numo9.workspace.dashboard import MINE, WidgetAnswer

    from .docrequests import progress

    found = rows(ctx)
    href = f"/p/{ctx.practice.public_id}/document-requests?outstanding=yes"
    if ctx.scope == MINE:
        href += "&scope=mine"
    items = [
        {
            "id": str(row.public_id),
            "number": row.number,
            "title": row.title,
            "organisation_id": str(row.organisation.public_id),
            "organisation_name": row.organisation.name,
            "due_date": row.due_date.isoformat() if row.due_date else None,
            "percent": progress(row)["percent"],
        }
        for row in found[:ITEMS]
    ]
    return WidgetAnswer(count=found.count(), href=href, items=items)


def register() -> None:
    """Add the tile to the practice home (``PracticeConfig.ready``)."""
    from numo9.workspace.dashboard import COUNT, Widget, register_widget

    register_widget(
        Widget(
            KEY,
            _("Outstanding document requests"),
            COUNT,
            provider,
            description=_("Requests sent to clients and not complete yet."),
            visible=visible,
            order=25,
        )
    )
