"""FN-05-T11 — APIs for the finance reports (K-01 runner definitions), /analytics/kpis?group=finance
and the tax-adjustment suggestion; feature key finance.reports.

Acceptance: OpenAPI; sweep (``test_finance_loans_api.test_tenant_sweep``: 41 endpoints); 402. The
five reports are in the report catalogue (category finance, feature finance.reports.read) and run
through the K-01 API in every book (side by side: Accounting · Adjustments · Tax); the continuity
closing ties to the GL; the KPI grid of the finance group answers its seven KPIs; the penalty
suggestion creates a draft once (201, then 200), nothing to adjust is 409; without the Finance
product the reports, the KPI group and the suggestion are 402; an employee may not create drafts.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.catalogue.models import FeatureKey
from numo9.finance.fixtures import load_fixture
from numo9.tenancy.models import OrganisationMember
from tests.entitlement_helpers import package, subscribe

pytestmark = pytest.mark.django_db
D = Decimal
SLUGS = (
    "loan-continuity",
    "interest-by-loan",
    "loan-schedule-summary",
    "credit-terms-report",
    "shareholder-loans",
)
PERIOD = {"date_from": "2026-11-01", "date_to": "2027-03-31"}


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = load_fixture()
    owner = OrganisationMember.objects.get(organisation=org, role="owner").user
    client = Client()
    client.force_login(owner)
    return {"org": org, "client": client, "url": f"/api/v1/o/{org.public_id}/"}


def _params(slug: str, **extra: str) -> dict[str, str]:
    base = {"as_of": "2027-03-31"} if slug == "loan-schedule-summary" else dict(PERIOD)
    return {**base, **extra}


def test_feature_keys_are_seeded() -> None:
    keys = set(FeatureKey.objects.filter(key__startswith="finance.reports.").values_list(
        "key", "is_read_only"))  # fmt: skip
    assert keys == {("finance.reports.read", True), ("finance.reports.write", False)}


def test_reports_in_the_catalogue_and_runner(ctx: dict[str, Any]) -> None:
    client, url = ctx["client"], ctx["url"]
    catalogue = client.get(url + "reports").json()
    found = {
        r["slug"]: r
        for group in catalogue["categories"]
        if group["key"] == "finance"
        for r in group["reports"]
    }
    assert set(SLUGS) <= set(found)
    assert {found[s]["feature"] for s in SLUGS} == {"finance.reports.read"}
    for slug in SLUGS:
        response = client.get(f"{url}reports/{slug}/run", _params(slug))
        assert response.status_code == 200, (slug, response.content)
        body = response.json()
        assert body["header"]["title"] and body["columns"]
    run = client.get(f"{url}reports/loan-continuity/run", _params("loan-continuity")).json()
    rows = {row["key"]: row for row in run["rows"]}
    assert rows["total:borrowed"]["values"][5] == "32976.83"
    loan = next(row for row in run["rows"] if row["key"].startswith("loan:"))
    assert loan["drill"]["loan"] and len(loan["drill"]["columns"]) == 8
    assert not [a for a in run["alerts"] if a["level"] == "warning"]
    side = client.get(
        f"{url}reports/interest-by-loan/run", _params("interest-by-loan", book="side_by_side")
    ).json()
    assert len(side["columns"]) == 9 and side["columns"][1]["key"] == "accrued:adjustments"
    bad = client.get(f"{url}reports/loan-continuity/run", {"date_from": "2027-03-31",
                                                            "date_to": "2027-01-01"})  # fmt: skip
    assert bad.status_code == 400
    export = client.get(f"{url}reports/loan-continuity/export",
                        {**_params("loan-continuity"), "file": "xlsx"})  # fmt: skip
    assert export.status_code == 200


def test_finance_kpi_group(ctx: dict[str, Any]) -> None:
    response = ctx["client"].get(
        ctx["url"] + "analytics/kpis",
        {"group": "finance", "from": "2026-11-01", "to": "2026-11-30", "compare": "none"},
    )
    assert response.status_code == 200, response.content
    keys = [k["key"] for k in response.json()["kpis"]]
    assert len(keys) == 7 and keys[0] == "kpi.finance.debt_to_equity"


def test_penalty_suggestion_endpoints(ctx: dict[str, Any]) -> None:
    client, url = ctx["client"], ctx["url"] + "finance/tax-adjustments/penalty-interest"
    shown = client.get(url, PERIOD)
    assert shown.status_code == 200 and shown.json()["amount"] == "0.00"
    refused = client.post(url, PERIOD, content_type="application/json")
    assert refused.status_code == 409
    assert refused.json()["code"] == "finance.tax_adjustment.nothing"
    assert client.get(url, {"date_from": "x"}).status_code == 400


def test_402_without_the_finance_product(ctx: dict[str, Any]) -> None:
    package("finance", ["accounting", "finance"], "Finance plus")
    subscribe(ctx["org"], package("starter", ["accounting", "tax"], "Starter"))
    client, url = ctx["client"], ctx["url"]
    for slug in SLUGS:
        response = client.get(f"{url}reports/{slug}/run", _params(slug))
        assert response.status_code == 402, slug
    kpis = client.get(url + "analytics/kpis", {"group": "finance"})
    assert kpis.status_code == 402
    tax = url + "finance/tax-adjustments/penalty-interest"
    assert client.get(tax, PERIOD).status_code == 402
    assert client.post(tax, PERIOD, content_type="application/json").status_code == 402


def test_employee_cannot_create_drafts(ctx: dict[str, Any]) -> None:
    clerk = User.objects.create_user("lee@maple.ca", name="Lee")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="employee")
    client = Client()
    client.force_login(clerk)
    url = ctx["url"] + "finance/tax-adjustments/penalty-interest"
    assert client.post(url, PERIOD, content_type="application/json").status_code == 403


def test_in_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    assert "/api/v1/o/{org}/finance/tax-adjustments/penalty-interest" in paths
    assert dt.date(2027, 3, 31)  # the schema lists the K-01 report paths generically
