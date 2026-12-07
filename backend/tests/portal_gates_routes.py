"""The portal's GET routes of one organisation, with random ids (O-05-T14 / T19 tests)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

from django.urls import URLPattern, URLResolver, get_resolver


def portal_get_routes() -> list[str]:
    found: list[str] = []

    def walk(patterns: Sequence[object], prefix: str) -> None:
        for item in patterns:
            if isinstance(item, URLResolver):
                walk(item.url_patterns, prefix + str(item.pattern))
            elif isinstance(item, URLPattern):
                view = getattr(item.callback, "view_class", None)
                route = prefix + str(item.pattern)
                if (
                    view is not None
                    and view.__module__.startswith("numo9.portal.")
                    and "o/<uuid:org>/portal/" in route
                    and hasattr(view, "get")
                ):
                    found.append(route)

    walk(get_resolver().url_patterns, "")
    return found


def portal_get_paths(organisation: Any) -> list[str]:
    return [
        "/"
        + route.replace("<uuid:org>", str(organisation.public_id)).replace(
            "<uuid:public_id>", str(uuid.uuid4())
        )
        for route in portal_get_routes()
    ]
