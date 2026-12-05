"""FN-05-T13 — the K-05 widget "Finance KPIs" (``finance_kpis``): H-13's Management KPIs body on the
finance group, gated by finance.reports.read.

The widget is in the library with validated settings (period, KPIs); on the loan fixture it answers
the four default finance KPIs (debt-to-equity, DSCR, interest coverage, discounts captured) for the
month with the link to the Finance group of the KPI screen; chosen KPIs are kept; without the
Finance product the dashboard answers the gate (402), never an error.
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.test import Client

from numo9.dashboard.data import widget_data
from numo9.dashboard.widgets import LIBRARY, BadSetting
from numo9.finance.fixtures import load_fixture
from numo9.finance.kpis import WIDGET_KPIS
from numo9.tenancy.models import OrganisationMember
from tests.entitlement_helpers import package, subscribe

pytestmark = pytest.mark.django_db
TODAY = dt.date(2026, 11, 30)


def test_widget_in_the_library() -> None:
    widget = LIBRARY["finance_kpis"]
    assert widget.feature == "finance.reports.read" and str(widget.name) == "Finance KPIs"
    assert widget.clean_settings({}) == {"period": "mtd"}
    assert widget.clean_settings({"kpis": ["kpi.finance.dscr"]})["kpis"] == ["kpi.finance.dscr"]
    with pytest.raises(BadSetting):
        widget.clean_settings({"period": "week"})


def test_widget_figures() -> None:
    org = load_fixture()
    owner = OrganisationMember.objects.get(organisation=org, role="owner").user
    body = widget_data("finance_kpis", org, owner, {}, today=TODAY)
    assert [k["key"] for k in body["kpis"]] == list(WIDGET_KPIS)
    assert body["group"] == "finance"
    assert body["href"].endswith("/reports/kpis?group=finance&preset=this_month")
    chosen = widget_data("finance_kpis", org, owner, {"kpis": ["kpi.finance.dscr"]}, today=TODAY)
    assert [k["key"] for k in chosen["kpis"]] == ["kpi.finance.dscr"]


def test_gated_without_the_finance_product() -> None:
    org = load_fixture()
    owner = OrganisationMember.objects.get(organisation=org, role="owner").user
    package("finance", ["accounting", "finance"], "Finance plus")
    subscribe(org, package("starter", ["accounting", "tax"], "Starter"))
    client = Client()
    client.force_login(owner)
    answer = client.get(f"/api/v1/o/{org.public_id}/dashboard/widgets/finance_kpis")
    assert answer.status_code == 402 and answer.json()["code"] == "dashboard.widget.gated"
