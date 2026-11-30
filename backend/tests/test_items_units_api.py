"""H-02-T10 — units of measure APIs: ``inventory/units``, ``inventory/conversions`` and
``inventory/units/convert``.

Acceptance: the routes are in the OpenAPI schema, declare permissions and feature keys, and pass
the tenant sweep; the catalogue, conversions and converter answer as the H-02 rules say.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client
from django.urls import include, path

from numo9.items.models import Item, Unit
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.tenancy.sweep import run_sweep
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db

#: The items routes alone, for the tenant sweep below.
urlpatterns = [path("api/v1/", include("numo9.items.urls"))]


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    who = people(org)
    client = Client()
    client.force_login(who["owner"])
    with org_context(org):
        chair = Item(organisation=org, code="CH-100", name="Oak dining chair")
        chair.save()
        units = {u.code: u for u in Unit.objects.all()}
    return {
        "org": org,
        "who": who,
        "client": client,
        "inv": f"/api/v1/o/{org.public_id}/inventory",
        "chair": chair,
        "units": units,
    }


def call(client: Client, method: str, url: str, data: Any = None) -> Any:
    return getattr(client, method)(url, data or {}, content_type="application/json")


def ok(response: Any, code: int = 200) -> Any:
    assert response.status_code == code, response.content
    return response.json() if code != 204 else None


def add(ctx: dict[str, Any], source: str, target: str, factor: str, item: bool = True) -> Any:
    return call(
        ctx["client"],
        "post",
        f"{ctx['inv']}/conversions",
        {
            "item": str(ctx["chair"].public_id) if item else None,
            "from_unit": str(ctx["units"][source].public_id),
            "to_unit": str(ctx["units"][target].public_id),
            "factor": factor,
        },
    )


# ---- the catalogue ------------------------------------------------------------------------------


def test_the_catalogue_lists_units_by_dimension_with_usage(ctx: dict[str, Any]) -> None:
    body = ok(ctx["client"].get(f"{ctx['inv']}/units"))
    assert body["count"] == 14
    assert body["counts"] == {"count": 6, "mass": 2, "volume": 2, "length": 2, "time": 2}
    each = next(u for u in body["results"] if u["code"] == "ea")
    assert each["name"] == "Each"
    assert each["is_system"] is True
    assert each["in_use"] == {"items": 1, "lines": 0}  # the chair is held in each
    assert {"pcs", "each"} <= set(each["aliases"])
    kg = next(u for u in body["results"] if u["code"] == "kg")
    assert kg["conversions"] == ["1 kg = 1000 g"]
    mass = ok(ctx["client"].get(f"{ctx['inv']}/units", {"dimension": "mass"}))
    assert [u["code"] for u in mass["results"]] == ["kg", "g"]
    found = ok(ctx["client"].get(f"{ctx['inv']}/units", {"q": "kilo"}))
    assert [u["code"] for u in found["results"]] == ["kg"]


def test_add_rename_and_delete_a_unit(ctx: dict[str, Any]) -> None:
    c, inv = ctx["client"], ctx["inv"]
    pallet = ok(
        call(c, "post", f"{inv}/units", {"code": "plt", "name": "Pallet", "dimension": "count"}),
        201,
    )
    assert (pallet["code"], pallet["name"], pallet["is_system"]) == ("plt", "Pallet", False)
    taken = call(c, "post", f"{inv}/units", {"code": "PLT", "name": "Other"})
    assert taken.status_code == 400
    assert "Pallet" in taken.json()["code"][0]
    renamed = ok(
        call(c, "patch", f"{inv}/units/{pallet['id']}", {"name_i18n": {"fr-ca": "Palette"}})
    )
    assert renamed["name_i18n"] == {"en-ca": "Pallet", "fr-ca": "Palette"}
    ok(call(c, "delete", f"{inv}/units/{pallet['id']}"), 204)
    assert c.get(f"{inv}/units/{pallet['id']}").status_code == 404


def test_a_default_unit_keeps_its_code(ctx: dict[str, Any]) -> None:
    box = ctx["units"]["box"]
    refused = call(ctx["client"], "patch", f"{ctx['inv']}/units/{box.public_id}", {"code": "bx"})
    assert refused.status_code == 400
    ok(call(ctx["client"], "patch", f"{ctx['inv']}/units/{box.public_id}", {"name": "Carton"}))


def test_deleting_a_unit_in_use_is_a_409(ctx: dict[str, Any]) -> None:
    each = ctx["units"]["ea"]
    refused = call(ctx["client"], "delete", f"{ctx['inv']}/units/{each.public_id}")
    assert refused.status_code == 409
    body = refused.json()
    assert body["code"] == "inventory.unit.in_use"
    assert body["detail"].startswith("Each can't be deleted: 1 items and 0 document lines")
    assert (body["items"], body["lines"]) == (1, 0)


# ---- conversions and the converter --------------------------------------------------------------


def test_item_conversions_and_the_tester(ctx: dict[str, Any]) -> None:
    c, inv = ctx["client"], ctx["inv"]
    box = ok(add(ctx, "box", "ea", "12"), 201)
    assert (box["scope"], box["label"]) == ("item", "1 box = 12 ea")
    ok(add(ctx, "case", "box", "2"), 201)
    listed = ok(c.get(f"{inv}/conversions", {"item": str(ctx["chair"].public_id)}))
    scopes = [(r["label"], r["scope"]) for r in listed["results"]]
    assert scopes[:2] == [("1 box = 12 ea", "item"), ("1 case = 2 box", "item")]
    assert ("1 kg = 1000 g", "global") in scopes
    tested = ok(
        c.get(f"{inv}/units/convert", {"item": str(ctx["chair"].public_id), "qty": "2 case"})
    )
    assert tested["text"] == "2 case = 48 ea"
    assert tested["path"] == ["case", "box", "ea"]
    assert [s["factor"] for s in tested["steps"]] == ["2", "12"]
    two_boxes = ok(
        c.get(
            f"{inv}/units/convert",
            {"item": str(ctx["chair"].public_id), "from": "box", "to": "ea", "qty": "2"},
        )
    )
    assert (two_boxes["factor"], two_boxes["result"]) == ("12", "24")


def test_the_converter_explains_a_missing_path(ctx: dict[str, Any]) -> None:
    answer = ctx["client"].get(
        f"{ctx['inv']}/units/convert", {"item": str(ctx["chair"].public_id), "qty": "3 kg"}
    )
    assert answer.status_code == 400
    assert answer.json()["code"] == "inventory.unit.no_conversion"
    assert "kg" in answer.json()["detail"]
    unknown = ctx["client"].get(f"{ctx['inv']}/units/convert", {"qty": "2 zz", "to": "ea"})
    assert unknown.status_code == 400
    assert "qty" in unknown.json()


def test_a_loop_and_a_bad_factor_are_refused(ctx: dict[str, Any]) -> None:
    ok(add(ctx, "case", "box", "2"), 201)
    ok(add(ctx, "box", "ea", "12"), 201)
    loop = add(ctx, "case", "ea", "30")
    assert loop.status_code == 400
    assert "loops back" in loop.json()["factor"][0]
    zero = add(ctx, "pk", "ea", "0")
    assert zero.status_code == 400
    assert zero.json()["factor"] == ["Enter a factor above zero, e.g. 12."]


def test_change_and_remove_a_conversion(ctx: dict[str, Any]) -> None:
    c, inv = ctx["client"], ctx["inv"]
    row = ok(add(ctx, "box", "ea", "12"), 201)
    changed = ok(call(c, "patch", f"{inv}/conversions/{row['id']}", {"factor": "10"}))
    assert changed["label"] == "1 box = 10 ea"
    ok(call(c, "delete", f"{inv}/conversions/{row['id']}"), 204)
    assert c.get(f"{inv}/conversions/{row['id']}").status_code == 404


def test_a_global_conversion(ctx: dict[str, Any]) -> None:
    made = ok(add(ctx, "pk", "ea", "6", item=False), 201)
    assert made["scope"] == "global"
    across = add(ctx, "kg", "ea", "6", item=False)
    assert across.status_code == 400  # a global conversion stays in one dimension


# ---- permissions, schema, sweep -----------------------------------------------------------------


def test_reading_needs_view_and_writing_needs_manage(ctx: dict[str, Any]) -> None:
    from numo9.accounts.models import User
    from numo9.tenancy.models import OrganisationMember

    org = ctx["org"]
    seller = User.objects.create_user("sal@maple.ca", name="Sal")
    OrganisationMember.objects.create(organisation=org, user=seller, role="sales")
    employee = User.objects.create_user("emp@maple.ca", name="Emp")
    OrganisationMember.objects.create(organisation=org, user=employee, role="employee")
    sales, staff = Client(), Client()
    sales.force_login(seller)
    staff.force_login(employee)
    assert sales.get(f"{ctx['inv']}/units").status_code == 200  # picks units on invoices
    assert call(sales, "post", f"{ctx['inv']}/units", {"code": "plt", "name": "P"}).status_code == (
        403
    )
    assert staff.get(f"{ctx['inv']}/units").status_code == 403


def test_openapi_documents_the_unit_endpoints() -> None:
    from drf_spectacular.generators import SchemaGenerator

    generator = SchemaGenerator()  # type: ignore[no-untyped-call]
    schema = generator.get_schema(request=None, public=True)  # type: ignore[no-untyped-call]
    paths = schema["paths"]
    for route in (
        "/api/v1/o/{org}/inventory/units",
        "/api/v1/o/{org}/inventory/units/{public_id}",
        "/api/v1/o/{org}/inventory/units/convert",
        "/api/v1/o/{org}/inventory/conversions",
        "/api/v1/o/{org}/inventory/conversions/{public_id}",
    ):
        assert route in paths, route
    names = {
        p["name"] for p in paths["/api/v1/o/{org}/inventory/units/convert"]["get"]["parameters"]
    }
    assert {"item", "from", "to", "qty"} <= names


@pytest.mark.tenant_isolation
def test_tenant_sweep_over_the_unit_routes() -> None:
    results = run_sweep(urlconf=__name__)
    unit_routes = [r for r in results if "units" in r.route or "conversions" in r.route]
    assert len(unit_routes) >= 5
    problems = [(r.route, r.problems) for r in results if r.problems]
    assert problems == []


def test_unit_names_follow_the_language_codes_never_do(ctx: dict[str, Any]) -> None:
    """H-02-T14: a unit's name is translatable (name_i18n), its code is not."""
    box = ctx["units"]["box"]
    with org_context(ctx["org"]):
        box.name_i18n = {"en-ca": "Box", "fr-ca": "Boîte"}
        box.save()
    english = ok(ctx["client"].get(f"{ctx['inv']}/units/{box.public_id}"))
    owner = ctx["who"]["owner"]
    owner.locale = "fr-CA"  # the person's language comes first (A-10-T14)
    owner.save()
    french = ok(ctx["client"].get(f"{ctx['inv']}/units/{box.public_id}"))
    assert (english["code"], english["name"]) == ("box", "Box")
    assert (french["code"], french["name"]) == ("box", "Boîte")
    # A unit without a French name falls back to English, still with its code.
    each = ok(ctx["client"].get(f"{ctx['inv']}/units/{ctx['units']['ea'].public_id}"))
    assert (each["code"], each["name"]) == ("ea", "Each")
    # Refusals come from the backend catalogue in the person's language.
    refused = call(ctx["client"], "post", f"{ctx['inv']}/conversions", {})
    assert refused.status_code == 400
    assert refused.json()["from_unit"] == ["Choisissez une unité."]
