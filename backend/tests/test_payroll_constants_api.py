"""N-01-T06 — ``GET /api/v1/o/<org>/payroll/constants?date=&province=`` (feature payroll.core).

Acceptance: returns values + edition. Also: Quebec plan, the organisation's province by default,
pay date default today, 400s (bad date / province, no tables, last year's tables), 402 without the
Payroll product, 403 without payroll.constants.view, OpenAPI.
"""

from __future__ import annotations

import datetime as dt
import io
from typing import Any

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client

from numo9.accounts.models import User
from numo9.orgsettings.service import get_settings
from numo9.payroll.constants import clear_cache
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.entitlement_helpers import package, subscribe

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _fresh() -> None:
    cache.clear()
    clear_cache()


@pytest.fixture
def ctx() -> dict[str, Any]:
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    owner = User.objects.create_user("dana@maple.ca", name="Dana Lee")
    OrganisationMember.objects.create(organisation=org, user=owner, role="owner")
    client = Client()
    client.force_login(owner)
    return {"org": org, "client": client, "url": f"/api/v1/o/{org.public_id}/payroll/constants"}


def get(ctx: dict[str, Any], **params: str) -> Any:
    return ctx["client"].get(ctx["url"], params)


def test_returns_values_and_edition(ctx: dict[str, Any]) -> None:
    response = get(ctx, date="2026-07-17", province="ON")
    assert response.status_code == 200, response.content
    data = response.json()
    assert data["pay_date"] == "2026-07-17"
    assert data["edition"]["name"] == "T4127 July 2026"
    assert data["edition"]["tax_year"] == 2026
    assert data["jurisdiction"] == "ON" and data["quebec"] is False
    assert data["pension"] == {
        "plan": "CPP",
        "rate": "0.0595",
        "base_rate": "0.0495",
        "ympe": "74600",
        "basic_exemption": "3500",
        "max_contribution": "4230.45",
        "second_rate": "0.04",
        "yampe": "85000",
        "second_max_contribution": "416",
    }
    assert data["ei"]["max_premium"] == "1123.07"
    assert data["federal"]["brackets"][0]["rate"] == "0.14"
    assert data["provincial"]["bpa"] == "12989"
    assert data["qpip"] is None


def test_january_pay_date_uses_the_january_edition(ctx: dict[str, Any]) -> None:
    data = get(ctx, date="2026-06-30", province="ON").json()
    assert data["edition"]["name"] == "T4127 January 2026"


def test_quebec(ctx: dict[str, Any]) -> None:
    data = get(ctx, date="2026-03-01", province="qc").json()
    assert data["pension"]["plan"] == "QPP" and data["pension"]["max_contribution"] == "4479.3"
    assert data["ei"]["rate"] == "0.013"
    assert data["qpip"]["max_insurable"] == "103000"


def test_province_defaults_to_the_organisations(ctx: dict[str, Any]) -> None:
    assert get(ctx, date="2026-03-01").json()["province"] == [
        "Choose the province or territory of employment (AB … YT)."
    ]
    settings = get_settings(ctx["org"])
    settings.physical_province = "AB"
    settings.save()
    data = get(ctx, date="2026-03-01").json()
    assert data["jurisdiction"] == "AB"


def test_date_defaults_to_today(ctx: dict[str, Any]) -> None:
    response = get(ctx, province="ON")
    today = dt.date.today()
    if today.year == 2026:
        assert response.status_code == 200 and response.json()["pay_date"] == today.isoformat()
    else:  # no edition in force for today: an explicit state, not a bad request
        assert response.status_code == 200 and response.json()["available"] is False


@pytest.mark.parametrize(
    ("params", "field", "code"),
    [
        ({"date": "17/07/2026", "province": "ON"}, "date", "payroll.constants.date"),
        ({"date": "2026-07-17", "province": "XX"}, "province", "payroll.constants.province"),
    ],
)
def test_bad_requests(ctx: dict[str, Any], params: dict[str, str], field: str, code: str) -> None:
    response = get(ctx, **params)
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == code and body[field]


@pytest.mark.parametrize(
    ("day", "code"),
    [("2025-12-31", "payroll.edition.none"), ("2027-01-08", "payroll.constants.tax_year")],
)
def test_no_edition_in_force_is_a_state_not_an_error(
    ctx: dict[str, Any], day: str, code: str
) -> None:
    response = get(ctx, date=day, province="ON")
    assert response.status_code == 200
    body = response.json()
    assert body["available"] is False and body["code"] == code and body["detail"]
    assert (body["pay_date"], body["province"]) == (day, "ON")


def test_402_without_the_payroll_product(ctx: dict[str, Any]) -> None:
    subscribe(ctx["org"], package("starter", ["accounting", "tax"], "Starter"))
    response = get(ctx, date="2026-07-17", province="ON")
    assert response.status_code == 402, response.content


def test_403_without_the_permission(ctx: dict[str, Any]) -> None:
    clerk = User.objects.create_user("sam@maple.ca", name="Sam Clerk")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="sales")
    client = Client()
    client.force_login(clerk)
    assert client.get(ctx["url"], {"date": "2026-07-17", "province": "ON"}).status_code == 403
    officer = User.objects.create_user("pat@maple.ca", name="Pat Payroll")
    OrganisationMember.objects.create(organisation=ctx["org"], user=officer, role="payroll")
    client.force_login(officer)
    assert client.get(ctx["url"], {"date": "2026-07-17", "province": "ON"}).status_code == 200


def test_openapi_documents_the_endpoint(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    found = [p for p in paths if p.endswith("/payroll/constants")]
    assert found
    assert paths[found[0]]["get"]["operationId"] == "payroll_constants"
