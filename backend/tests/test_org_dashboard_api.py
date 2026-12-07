"""K-05-T06 — ``/api/v1/o/<org>/dashboard``: the layout (role default the first time, every widget
with its state), save (validated, 400 naming the problem) and reset; one endpoint per widget with
the person's settings (query parameters override them); entitlement-aware — a widget outside the
package answers **402 with its gate** (product, packages), not an error, while the other widgets
answer; a widget the person may not see answers 403 naming the permission; unknown → 404;
another organisation → 404."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.dashboard.widgets import ROLE_DEFAULTS
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.auth_helpers import make_user
from tests.org_dashboard_helpers import dashboard_books

pytestmark = pytest.mark.django_db


class NoTax:
    def allows(self, organisation: Any, key: str) -> bool:
        return not key.startswith("tax.")


@pytest.fixture
def books() -> dict[str, Any]:
    books = dashboard_books()
    client = Client()
    client.force_login(books["owner"])
    books["client"] = client
    books["base"] = f"/api/v1/o/{books['org'].public_id}/dashboard"
    return books


def test_layout_save_and_reset(books: dict[str, Any]) -> None:
    client, base = books["client"], books["base"]
    layout = client.get(base).json()
    assert [w["key"] for w in layout["widgets"]] == list(ROLE_DEFAULTS["owner"])
    assert layout["role"] == "owner" and not layout["customised"]
    # 9 K-05 widgets + FN-03-T17 loan payments + H-09-T11 top items by margin + H-13-T10 / FN-05-T13
    # KPIs + G-09-T32 taxes due + O-04-T16 deadline calendar + P-05-T09 disputes
    assert len(layout["library"]) == 16
    assert all(w["state"] == "available" for w in layout["widgets"])
    assert {w["key"]: w["on_dashboard"] for w in layout["library"]}["account_watchlist"] is False

    order = [{"key": "pnl_snapshot", "settings": {"period": "ytd"}}, {"key": "bank_cash"}]
    saved = client.put(base, {"widgets": order}, content_type="application/json")
    assert saved.status_code == 200, saved.content
    assert [w["key"] for w in saved.json()["widgets"]] == ["pnl_snapshot", "bank_cash"]
    assert client.get(base).json()["customised"] is True
    for body, code in (
        ({"widgets": [{"key": "ads"}]}, "dashboard.unknown_widget"),
        ({"widgets": ["bank_cash", "bank_cash"]}, "dashboard.duplicate_widget"),
        ({"widgets": [{"key": "cash_in_out", "settings": {"months": 5}}]}, "dashboard.bad_setting"),
        ({"widgets": "bank_cash"}, "dashboard.bad_layout"),
    ):
        refused = client.put(base, body, content_type="application/json")
        assert refused.status_code == 400 and refused.json()["code"] == code, body
    reset = client.post(f"{base}/reset")
    assert [w["key"] for w in reset.json()["widgets"]] == list(ROLE_DEFAULTS["owner"])


def test_widget_endpoints_use_the_settings(books: dict[str, Any]) -> None:
    client, base = books["client"], books["base"]
    client.put(
        base,
        {"widgets": [{"key": "pnl_snapshot", "settings": {"period": "ytd"}}]},
        content_type="application/json",
    )
    pnl = client.get(f"{base}/widgets/pnl_snapshot").json()
    assert pnl["widget"] == "pnl_snapshot" and pnl["period"] == "ytd"
    assert client.get(f"{base}/widgets/pnl_snapshot", {"period": "mtd"}).json()["period"] == "mtd"
    cash = client.get(f"{base}/widgets/cash_in_out", {"months": "3"}).json()
    assert len(cash["months"]) == 3
    for key in ROLE_DEFAULTS["owner"]:
        answer = client.get(f"{base}/widgets/{key}")
        assert answer.status_code == 200, (key, answer.content[:300])
        assert answer.json()["widget"] == key and answer.json()["as_of"]
    assert client.get(f"{base}/widgets/advertising").status_code == 404


def test_gated_widget_answers_its_gate(books: dict[str, Any], settings: Any) -> None:
    settings.NUMO9_ENTITLEMENT_RESOLVER = "tests.test_org_dashboard_api.NoTax"
    client, base = books["client"], books["base"]
    gated = client.get(f"{base}/widgets/deadlines")
    assert gated.status_code == 402
    body = gated.json()
    assert body["gated"] is True and body["code"] == "dashboard.widget.gated"
    assert (body["widget"], body["product"], body["product_name"]) == ("deadlines", "tax", "Tax")
    assert isinstance(body["packages"], list)
    layout = client.get(base).json()
    assert {w["key"]: w["state"] for w in layout["widgets"]}["deadlines"] == "gated"
    assert client.get(f"{base}/widgets/bank_cash").status_code == 200  # the others still answer


def test_permissions_and_tenancy(books: dict[str, Any]) -> None:
    org, base = books["org"], books["base"]
    seller = make_user("seller@refined.ca", name="Seller")
    OrganisationMember.objects.create(organisation=org, user=seller, role="sales")
    client = Client()
    client.force_login(seller)
    layout = client.get(base).json()
    assert [w["key"] for w in layout["widgets"]] == list(ROLE_DEFAULTS["sales"])
    states = {w["key"]: w["state"] for w in layout["library"]}
    assert states["approvals"] == "available"
    forbidden = [k for k, s in states.items() if s == "forbidden"]
    for key in forbidden:
        answer = client.get(f"{base}/widgets/{key}")
        assert answer.status_code == 403 and answer.json()["code"] == "dashboard.widget.forbidden"
        assert answer.json()["permission"]
    assert client.get(f"{base}/widgets/approvals").status_code == 200
    other = Organisation.objects.create(name="Elsewhere Ltd.")
    assert client.get(f"/api/v1/o/{other.public_id}/dashboard").status_code == 404
