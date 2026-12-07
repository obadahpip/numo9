"""Practice isolation sweep for the practice-management API (O-01-T07, O-02-T11).

The A-01 tenant sweep covers organisation-scoped URLs; ``/api/v1/practice/…`` is exempt from it
because a practice is not an organisation. This sweep does the same job for practice records:
every URL pattern of the ``numo9.practice`` app is enumerated and, signed in as a member of the
*own* practice, each verb is sent

1. with the *other* practice's ids in the path (or ``?practice=`` / body ``practice`` = the other
   practice when the path has no id) → must answer 404 (405 for a verb the view doesn't have);
2. with the own practice's ids → at least one verb must answer something other than 404, else the
   URL was built wrongly and step 1 proved nothing.

``ids`` maps each path parameter to ``(own id, other id)``; a route whose parameters are not all
given is reported as a problem (a new route must be added to the sweep).
"""

from __future__ import annotations

import re
from typing import Any

from django.test import Client
from django.urls import URLPattern, URLResolver, get_resolver

VERBS = ("get", "post", "put", "patch", "delete")
PARAM = re.compile(r"<(?:\w+:)?(\w+)>")


def practice_routes(apps: tuple[str, ...] = ("numo9.practice.",)) -> list[str]:
    """Route templates (``practice/services/<uuid:service_id>``) of the numo9.practice app (or
    the given app module prefixes, e.g. ``numo9.deadlines.`` — O-04-T12)."""
    found: list[str] = []

    def walk(patterns: list[Any], prefix: str) -> None:
        for item in patterns:
            if isinstance(item, URLResolver):
                walk(item.url_patterns, prefix + str(item.pattern))
            elif isinstance(item, URLPattern):
                view = getattr(item.callback, "view_class", None) or getattr(
                    item.callback, "cls", None
                )
                if view is not None and view.__module__.startswith(apps):
                    found.append(prefix + str(item.pattern))

    walk(get_resolver().url_patterns, "")
    return found


def _send(client: Client, verb: str, url: str, body: dict[str, Any]) -> int:
    if verb == "get":
        return int(client.get(url).status_code)
    return int(getattr(client, verb)(url, body, content_type="application/json").status_code)


def sweep(
    client: Client,
    own: str,
    other: str,
    ids: dict[str, tuple[Any, Any]],
    apps: tuple[str, ...] = ("numo9.practice.",),
) -> list[str]:
    """Problems found (empty = isolated). ``own`` / ``other``: practice public ids."""
    problems: list[str] = []
    for route in practice_routes(apps):
        params = PARAM.findall(route)
        if any(p not in ids for p in params):
            problems.append(f"{route}: no ids for {[p for p in params if p not in ids]}")
            continue

        def build(which: int, route: str = route) -> str:
            return "/" + PARAM.sub(lambda m: str(ids[m.group(1)][which]), route)

        foreign = build(1)
        practice = other if not params else own
        for verb in VERBS:
            url = f"{foreign}?practice={practice}" if verb == "get" else foreign
            code = _send(client, verb, url, {"practice": practice})
            if code not in (404, 405):
                problems.append(f"{verb.upper()} {route} with the other practice's ids → {code}")
        mine = build(0)
        answers = []
        for verb in VERBS:
            url = f"{mine}?practice={own}" if verb == "get" else mine
            code = _send(client, verb, url, {"practice": own})
            answers.append(code)
            if code not in (404, 405):
                break
        if all(code in (404, 405) for code in answers):
            problems.append(f"{route}: own ids answered {answers} — the sweep proved nothing")
    return problems
