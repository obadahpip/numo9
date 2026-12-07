"""O-01-T07 — ``/api/v1/practice/services`` (+ prices, archive, categories, tax codes).

Acceptance: CRUD works; a service id of another practice → 404 (practice sweep over every route of
the app); filters and search; accountants read but every change answers 403; the OpenAPI schema
documents every endpoint.
"""

from __future__ import annotations

from typing import Any

import pytest
import yaml
from django.test import Client

from numo9.practice import catalogue
from numo9.practice.models import Service, ServicePrice
from tests.practice_helpers import registered_books
from tests.practice_sweep import sweep
from tests.workspace_helpers import member, practice, user

pytestmark = pytest.mark.django_db

API = "/api/v1/practice"


def _browser(person: Any) -> Client:
    browser = Client()
    browser.force_login(person)
    return browser


class World:
    def __init__(self) -> None:
        self.admin_user = user("oa@lakeview.ca", "Olivia Admin")
        self.firm = practice("Lakeview CPA", self.admin_user)
        self.books = registered_books(self.firm)
        self.sam = user("sam@lakeview.ca", "Sam Patel")
        member(self.firm, self.sam)
        self.admin = _browser(self.admin_user)
        self.accountant = _browser(self.sam)
        rival_admin = user("boss@rival.ca")
        self.rival = practice("Rival LLP", rival_admin)
        registered_books(self.rival, "Rival books")
        self.outsider = _browser(rival_admin)
        self.p = str(self.firm.public_id)

    def create(self, browser: Client | None = None, **body: Any) -> Any:
        values = {
            "practice": self.p,
            "name": "Monthly bookkeeping",
            "billing_type": "monthly",
            "default_tax_code": "sales.ON.standard",
            "price": "350.00",
            **body,
        }
        return (browser or self.admin).post(
            f"{API}/services", values, content_type="application/json"
        )

    def patch(self, browser: Client, path: str, body: dict[str, Any]) -> Any:
        return browser.patch(f"{API}/{path}", body, content_type="application/json")


@pytest.fixture
def w() -> World:
    return World()


def test_openapi_documents_every_endpoint(w: World) -> None:
    paths = yaml.safe_load(w.admin.get("/api/schema/").content)["paths"]
    expected = {
        "/api/v1/practice/services": {"get", "post"},
        "/api/v1/practice/services/tax-codes": {"get"},
        "/api/v1/practice/services/{service_id}": {"get", "patch", "delete"},
        "/api/v1/practice/services/{service_id}/archive": {"post", "delete"},
        "/api/v1/practice/services/{service_id}/prices": {"get", "post"},
        "/api/v1/practice/services/{service_id}/prices/{price_id}": {"delete"},
        "/api/v1/practice/service-categories": {"get", "post"},
    }
    for path, methods in expected.items():
        assert set(paths[path]) >= methods, path


def test_create_read_update_with_a_suggested_code(w: World) -> None:
    created = w.create(deliverables=[{"key": "rec", "label": "Reconcile", "kind": "task"}])
    assert created.status_code == 201, created.json()
    body = created.json()
    assert body["code"] == "SVC-001" and body["warnings"] == []
    assert body["price_today"]["amount"] == "350.00" and body["next_price"] is None
    assert body["billing_type_label"] == "Monthly"
    one = w.admin.get(f"{API}/services/{body['id']}").json()
    assert one["deliverables"][0]["key"] == "rec"
    changed = w.patch(w.admin, f"services/{body['id']}", {"portal_visible": True, "name": "Books"})
    assert changed.status_code == 200 and changed.json()["portal_visible"] is True
    assert w.create(name="Other").json()["code"] == "SVC-002"


def test_refusals_come_back_with_code_and_field(w: World) -> None:
    refused = w.create(default_tax_code="purchase.ON.standard")
    assert refused.status_code == 400
    assert refused.json()["code"] == "practice.service.tax_code_side"
    assert refused.json()["field"] == "default_tax_code"
    bad_price = w.create(price="-5")
    assert (bad_price.json()["code"], bad_price.json()["field"]) == (
        "practice.price.amount",
        "amount",
    )
    w.create(code="SVC-9")
    taken = w.create(code="svc-9", name="Two")
    assert (taken.json()["code"], taken.json()["field"]) == ("practice.service.code_taken", "code")


def test_list_filters_and_search(w: World) -> None:
    cat = w.admin.post(
        f"{API}/service-categories",
        {"practice": w.p, "name": "Payroll"},
        content_type="application/json",
    ).json()
    w.create(name="Payroll run", billing_type="per_unit", unit_label="employee", category=cat["id"])
    w.create(
        name="GST/HST return",
        billing_type="quarterly",
        portal_visible=True,
        description="Quarterly filing",
    )
    gone = w.create(name="Old service").json()
    w.admin.post(f"{API}/services/{gone['id']}/archive")

    def names(**params: str) -> list[str]:
        query = "&".join(f"{k}={v}" for k, v in {"practice": w.p, **params}.items())
        return [s["name"] for s in w.admin.get(f"{API}/services?{query}").json()["services"]]

    assert names() == ["GST/HST return", "Payroll run"]
    listing = w.admin.get(f"{API}/services?practice={w.p}").json()
    assert (listing["count"], listing["archived_count"]) == (2, 1)
    assert names(archived="true") == ["Old service"]
    assert names(archived="all") == ["GST/HST return", "Old service", "Payroll run"]
    assert names(q="quarterly") == ["GST/HST return"]
    assert names(q="SVC-001") == ["Payroll run"]
    assert names(category=cat["id"]) == ["Payroll run"]
    assert names(category="none") == ["GST/HST return"]
    assert names(portal_visible="true") == ["GST/HST return"]
    categories = w.admin.get(f"{API}/service-categories?practice={w.p}").json()["categories"]
    assert categories == [{"id": cat["id"], "name": "Payroll", "service_count": 1}]


def test_archive_and_undo(w: World) -> None:
    sid = w.create().json()["id"]
    archived = w.admin.post(f"{API}/services/{sid}/archive").json()
    assert archived["archived"] is True
    assert w.admin.delete(f"{API}/services/{sid}/archive").json()["archived"] is False


def test_prices_schedule_and_withdraw(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    import datetime as dt

    monkeypatch.setattr(catalogue, "today", lambda: dt.date(2026, 12, 6))
    sid = w.create().json()["id"]
    future = w.admin.post(
        f"{API}/services/{sid}/prices",
        {"amount": "375", "effective_from": "2027-01-01"},
        content_type="application/json",
    )
    assert future.status_code == 201 and future.json()["amount"] == "375.00"
    schedule = w.admin.get(f"{API}/services/{sid}/prices").json()["prices"]
    assert [(p["amount"], p["effective_from"], p["effective_to"]) for p in schedule] == [
        ("350.00", "2026-12-06", "2026-12-31"),
        ("375.00", "2027-01-01", None),
    ]
    assert (
        w.admin.get(f"{API}/services/{sid}").json()["next_price"]["effective_from"] == "2027-01-01"
    )
    past = w.admin.post(
        f"{API}/services/{sid}/prices",
        {"amount": "1", "effective_from": "2026-01-01"},
        content_type="application/json",
    )
    assert past.status_code == 400 and past.json()["code"] == "practice.price.past"
    assert w.admin.delete(f"{API}/services/{sid}/prices/{future.json()['id']}").status_code == 204
    started = w.admin.delete(f"{API}/services/{sid}/prices/{schedule[0]['id']}")
    assert started.status_code == 400 and started.json()["code"] == "practice.price.started"


def test_delete_unused_and_refuse_used(w: World) -> None:
    sid = w.create().json()["id"]
    used = w.create(name="Used").json()["id"]
    counter = lambda service: 3 if str(service.public_id) == used else 0  # noqa: E731
    catalogue.register_usage_counter(counter)
    try:
        refused = w.admin.delete(f"{API}/services/{used}")
        assert refused.status_code == 409
        assert (refused.json()["code"], refused.json()["count"]) == ("practice.service.in_use", 3)
        assert w.admin.delete(f"{API}/services/{sid}").status_code == 204
        assert w.admin.get(f"{API}/services/{sid}").status_code == 404
        assert (
            ServicePrice.objects.for_practice(w.firm).filter(deleted_at__isnull=True).count() == 1
        )
    finally:
        catalogue.USAGE_COUNTERS.remove(counter)


def test_tax_codes_for_registered_and_unregistered_practices(w: World) -> None:
    answer = w.admin.get(f"{API}/services/tax-codes?practice={w.p}").json()
    codes = [c["code"] for c in answer["codes"]]
    assert answer["registered"] is True and "sales.ON.standard" in codes
    assert all(c.startswith("sales.") for c in codes)
    lone = user("solo@books.ca")
    solo = practice("Solo Books", lone)
    unregistered = _browser(lone).get(f"{API}/services/tax-codes?practice={solo.public_id}").json()
    assert unregistered["registered"] is False and unregistered["billing_organisation"] is None
    assert unregistered["codes"] == [
        {
            "id": "sales.out_of_scope",
            "code": "sales.out_of_scope",
            "name": "Out of scope (not GST/HST-registered)",
            "side": "sales",
            "type": "out_of_scope",
            "effective_from": "2000-01-01",
            "effective_to": None,
        }
    ]
    assert {c["side"] for c in answer["codes"]} == {"sales"}
    created = w.create(_browser(lone), practice=str(solo.public_id))
    assert created.json()["warnings"] == ["practice.service.not_registered"]


def test_accountants_read_but_cannot_change(w: World) -> None:
    sid = w.create().json()["id"]
    assert w.accountant.get(f"{API}/services?practice={w.p}").status_code == 200
    assert w.accountant.get(f"{API}/services/{sid}").status_code == 200
    assert w.create(w.accountant).status_code == 403
    assert w.patch(w.accountant, f"services/{sid}", {"name": "X"}).status_code == 403
    assert w.accountant.post(f"{API}/services/{sid}/archive").status_code == 403
    assert w.accountant.delete(f"{API}/services/{sid}").status_code == 403


def test_another_practice_gets_404_everywhere(w: World) -> None:
    mine = w.create().json()["id"]
    other_service = catalogue.create_service(
        w.rival,
        name="Rival service",
        code="R-1",
        billing_type="monthly",
        default_tax_code="sales.ON.standard",
        price="1",
    ).service
    my_price = ServicePrice.objects.for_practice(w.firm).get(service__public_id=mine)
    other_price = ServicePrice.objects.for_practice(w.rival).get(service=other_service)
    problems = sweep(
        w.admin,
        w.p,
        str(w.rival.public_id),
        {
            "service_id": (mine, other_service.public_id),
            "price_id": (my_price.public_id, other_price.public_id),
        },
    )
    # Engagement routes (O-02) are swept by test_practice_engagements_api.py with their ids.
    assert [
        p for p in problems if "service" in p.split(" ")[0] or "service" in p.split(":")[0]
    ] == []
    # The rival's admin sees nothing of ours either.
    assert w.outsider.get(f"{API}/services/{mine}").status_code == 404
    assert w.outsider.get(f"{API}/services?practice={w.p}").status_code == 404
    assert Service.objects.for_practice(w.rival).count() == 1  # nothing created over there
