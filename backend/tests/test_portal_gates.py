"""O-05-T14 — gated sections answer an explicit gate, never a redirect. Acceptance (gap-06): "No
portal route returns redirect for gated feature" — for an organisation whose package lacks Tax and
Finance, every portal GET route answers 200 or a 402 that names the feature, the product and the
packages that include it (the gate panel's data), never a 3xx; the session carries the package
name for the panel."""

from __future__ import annotations

from collections.abc import Sequence

import pytest
from django.urls import URLPattern, URLResolver, get_resolver

from tests.entitlement_helpers import package, subscribe
from tests.portal_helpers import browser, portal_world

pytestmark = pytest.mark.django_db


def _portal_get_routes() -> list[str]:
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
                    and ("o/<uuid:org>/portal/" in route and hasattr(view, "get"))
                ):
                    found.append(route)

    walk(get_resolver().url_patterns, "")
    return found


@pytest.mark.gap("gap-06")
def test_no_portal_route_redirects_a_gated_feature() -> None:
    w = portal_world(chart=True)
    org = w["org"]
    package("complete", ["accounting", "tax", "finance"], name="Complete")
    subscribe(org, package("basic", ["accounting"], name="Basic"))
    client = browser(w["owner"])
    session = client.get(f"/api/v1/o/{org.public_id}/portal/session").json()
    assert session["state"]["package"] == "basic" and session["state"]["package_name"] == "Basic"
    routes = _portal_get_routes()
    assert len(routes) >= 10
    import uuid

    seen: dict[str, int] = {}
    for route in routes:
        url = "/" + route.replace("<uuid:org>", str(org.public_id))
        url = url.replace("<uuid:public_id>", str(uuid.uuid4()))
        answer = client.get(url)
        seen[route] = answer.status_code
        assert not 300 <= answer.status_code < 400, (route, answer.status_code)
    gated = {r: s for r, s in seen.items() if s == 402}
    assert any(r.endswith("portal/taxes") for r in gated)
    assert any(r.endswith("portal/loans") for r in gated)
    body = client.get(f"/api/v1/o/{org.public_id}/portal/loans").json()
    assert body["code"] == "entitlement.feature_not_in_package"
    assert body["product"] == "finance" and body["product_name"] == "Finance"
    assert {"code": "complete", "name": "Complete"} in body["packages"]
    home = client.get(f"/api/v1/o/{org.public_id}/portal/home").json()
    assert home["kpis"][0]["state"] == "available"  # cash: Accounting
