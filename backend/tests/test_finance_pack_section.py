"""FN-05-T16 — the K-06 management-pack section "Financing" and the KPI group sections in the pack
builder.

Acceptance: section available in pack. ``financing`` is a K-06 section type (owner finance, feature
finance.reports.read, option report) that validates in a pack definition and renders the loan
continuity (or another finance report) for the pack's period and book as a ``report`` content with
the screen's figures; H-13's KPI group sections are K-06 section types too (``kpis_inventory``,
``kpis_finance``) rendering ``metrics``; the builder's section list (API) offers all three, marked
unavailable without the product; a whole pack run with the three sections collects them.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client

from numo9.finance.fixtures import load_fixture
from numo9.packs.generator import collect
from numo9.packs.models import PackRun
from numo9.packs.sections import SectionContext, registry, validate_sections
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.entitlement_helpers import package, subscribe
from tests.pack_helpers import definition

pytestmark = pytest.mark.django_db
PARAMS = {"date_from": dt.date(2026, 11, 1), "date_to": dt.date(2027, 3, 31), "book": "accounting"}
SECTIONS: list[dict[str, Any]] = [
    {"key": "financing"},
    {"key": "financing", "options": {"report": "interest_by_loan"}},
    {"key": "kpis_finance"},
    {"key": "kpis_inventory"},
]


def _context(org: Any, key: str, **options: Any) -> SectionContext:
    return SectionContext(org, dict(PARAMS), registry.get(key).clean_options(options))


def test_section_types_are_registered() -> None:
    financing = registry.get("financing")
    assert (financing.owner, financing.feature, financing.group) == (
        "finance", "finance.reports.read", "reports")  # fmt: skip
    assert str(financing.label) == "Financing"
    assert financing.clean_options({}) == {"report": "loan_continuity"}
    assert registry.get("kpis_finance").feature == "finance.reports.read"
    assert registry.get("kpis_inventory").feature == "inventory.analytics.read"
    assert str(registry.get("kpis_finance").label) == "Management KPIs — Finance"
    assert [s["key"] for s in validate_sections(SECTIONS)] == [s["key"] for s in SECTIONS]


def test_financing_renders_the_continuity_and_kpis_render_metrics() -> None:
    org = load_fixture()
    with org_context(org):
        content = registry.get("financing").render(_context(org, "financing")).as_dict()
        kpis = registry.get("kpis_finance").render(_context(org, "kpis_finance")).as_dict()
    assert content["kind"] == "report" and content["title"] == "Financing — Loan continuity"
    rows = {r["key"]: r for r in content["body"]["rows"]}
    assert rows["total:borrowed"]["values"][5] == "32976.83"
    assert kpis["kind"] == "metrics" and len(kpis["body"]["metrics"]) == 7
    assert kpis["title"] == "Management KPIs — Finance"


def test_pack_run_collects_the_sections() -> None:
    org = load_fixture()
    with org_context(org):
        pack = definition(org, "Financing pack", SECTIONS)
        run = PackRun.objects.create(
            organisation=org,
            definition=pack,
            sections=pack.sections,
            params={"date_from": "2026-11-01", "date_to": "2027-03-31", "book": "tax"},
        )
    contents, _version = collect(run)
    assert [c["key"] for c in contents] == [s["key"] for s in SECTIONS]
    assert contents[1]["title"] == "Financing — Interest by loan and period"


def test_builder_lists_the_sections_unavailable_without_the_product() -> None:
    org = load_fixture()
    owner = OrganisationMember.objects.get(organisation=org, role="owner").user
    client = Client()
    client.force_login(owner)
    package("finance", ["accounting", "finance"], "Finance plus")
    subscribe(org, package("starter", ["accounting", "tax"], "Starter"))
    found = client.get(f"/api/v1/o/{org.public_id}/reports/packs/sections")
    assert found.status_code == 200
    listed = {s["key"]: s for s in found.json()["sections"]}
    assert {"financing", "kpis_finance", "kpis_inventory"} <= set(listed)
    assert listed["financing"]["available"] is False
    assert listed["kpis_finance"]["available"] is False
