"""Self-service isolation sweep (M-06-T04): the A-01 router sweep checks other *organisations*;
this one checks other *employees of the same organisation* on every ``/me/`` endpoint.

``run_me_sweep(urlconf, people, objects)``:

- ``people`` — two employees of one organisation, ``{"a": (worker, user), "b": (worker, user)}``,
  each linked to their own sign-in;
- ``objects`` — for every route name whose URL carries an object id, the ids of A's and B's own
  record: ``{"me-pay-stub": (a_id, b_id), …}`` (an object route without ids fails the sweep:
  every endpoint must be covered).

Every endpoint of ``urlconf`` under ``o/<org>/me`` is requested **signed in as B**:

1. object routes with **A's** id, every verb (GET, POST, PUT, PATCH, DELETE) → only 404 (or 405 for
   a verb the view doesn't have) — a 400, 403 or 2xx would show the record exists;
2. every route, GET → the answer never contains anything of A's: A's object ids, A's worker id or
   name (lists, cards and summaries included);
3. object routes with **B's own** id → at least one verb is not a 404 (the URL was built right, so
   step 1 proved something); list routes → GET is not a 404.

Everything runs in a transaction that is rolled back. ``tests/test_people_me_sweep.py`` runs it
in CI over ``numo9.people.me_urls`` (and proves a leaky view fails it).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from django.db import transaction
from django.test import Client
from django.test.utils import override_settings
from django.urls import URLPattern, URLResolver, get_resolver

VERBS: tuple[str, ...] = ("get", "post", "put", "patch", "delete")
SAFE: frozenset[int] = frozenset({404, 405})
ME = re.compile(r"(^|/)o/<uuid:org>/me(/|$)")


@dataclass
class MeResult:
    name: str
    route: str
    statuses: dict[str, int] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


def _patterns(resolver: URLResolver, prefix: str = "") -> Iterator[tuple[str, URLPattern]]:
    for item in resolver.url_patterns:
        if isinstance(item, URLResolver):
            yield from _patterns(item, prefix + str(item.pattern))
        elif isinstance(item, URLPattern):
            yield prefix + str(item.pattern), item


def me_endpoints(urlconf: str) -> list[tuple[str, str]]:
    """``(route name, route)`` of every self-service endpoint of ``urlconf``."""
    found = []
    for route, pattern in _patterns(get_resolver(urlconf)):
        if ME.search(route):
            found.append((pattern.name or route, route))
    return found


def _url(route: str, org: Any, public_id: str | None) -> str:
    path = route.replace("<uuid:org>", str(org.public_id))
    if public_id is not None:
        path = path.replace("<uuid:public_id>", public_id)
    return "/" + path.lstrip("/")


class _Rollback(Exception):
    pass


def _call(client: Client, verb: str, url: str) -> Any:
    """One request in a savepoint that is rolled back (a POST to B's own record changes
    nothing for the next verb)."""
    with transaction.atomic():
        answer = getattr(client, verb)(url, {}, content_type="application/json")
        transaction.set_rollback(True)
        return answer


def _sweep_one(
    client: Client,
    org: Any,
    name: str,
    route: str,
    ids: tuple[str, str] | None,
    a_texts: set[str],
) -> MeResult:
    result = MeResult(name=name, route=route)
    has_object = "<uuid:public_id>" in route
    if has_object and ids is None:
        result.problems.append("no sweep objects for this route: register A's and B's")
        return result
    a_id, b_id = ids if ids is not None else (None, None)
    if has_object:
        foreign = _url(route, org, a_id)
        for verb in VERBS:
            code = _call(client, verb, foreign).status_code
            result.statuses[f"a:{verb.upper()}"] = code
            if code not in SAFE:
                result.problems.append(f"{verb.upper()} {foreign} as B → {code}, expected 404")
    own = _url(route, org, b_id)
    own_codes: dict[str, int] = {}
    for verb in VERBS:
        answer = _call(client, verb, own)
        own_codes[verb] = answer.status_code
        if verb == "get" and answer.status_code < 300:
            text = _text(answer)
            for value in sorted(a_texts):
                if value and value in text:
                    result.problems.append(f"GET {own} as B shows A's {value!r}")
    result.statuses.update({f"own:{v.upper()}": c for v, c in own_codes.items()})
    unreachable = all(c == 404 for c in own_codes.values()) or (
        not has_object and own_codes["get"] == 404
    )
    if unreachable:
        result.problems.append(
            f"{own} answers 404 to B for its own record — the sweep can't reach it"
        )
    return result


def run_me_sweep(
    urlconf: str, people: dict[str, tuple[Any, Any]], objects: dict[str, tuple[str, str]]
) -> list[MeResult]:
    a_worker, _a_user = people["a"]
    b_worker, b_user = people["b"]
    org = b_worker.organisation
    a_ids = {a for a, _b in objects.values()} | {str(a_worker.public_id)}
    a_texts = a_ids | {a_worker.display_name, a_worker.legal_name}
    results: list[MeResult] = []
    with override_settings(ROOT_URLCONF=urlconf, ALLOWED_HOSTS=["*"]):
        try:
            with transaction.atomic():
                client = Client(raise_request_exception=False)
                client.force_login(b_user)
                for name, route in me_endpoints(urlconf):
                    results.append(_sweep_one(client, org, name, route, objects.get(name), a_texts))
                raise _Rollback
        except _Rollback:
            pass
    return results


def _text(answer: Any) -> str:
    content = getattr(answer, "content", b"")
    try:
        return json.dumps(json.loads(content), ensure_ascii=False)
    except (ValueError, TypeError):
        return content.decode("utf-8", "replace") if isinstance(content, bytes) else str(content)


__all__ = ["MeResult", "me_endpoints", "run_me_sweep"]
