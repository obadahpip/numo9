"""H-13-T07 — fixed-cost account-group mapping API: ``GET`` / ``PUT
/api/v1/o/<org>/analytics/kpis/cost-accounts``.

Acceptance: the mapping is saved and audited. Also: the choices (expense accounts, sub-type
groups), refusals per entry with nothing saved (not an expense account, fixed and variable at
once, unknown group), replacement keeps unchanged rows and soft-deletes removed ones, the KPIs read
the new mapping, permissions, tenant sweep."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client
from django.urls import include, path

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.audit.service import object_id_of
from numo9.kpis.evaluation import evaluate_period
from numo9.kpis.models import KpiCostAccount
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.kpi_helpers import OCT, kpi_books

pytestmark = pytest.mark.django_db
urlpatterns = [path("api/v1/", include("numo9.kpis.urls"))]


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = kpi_books()
    client = Client()
    client.force_login(books["owner"])
    url = f"/api/v1/o/{books['org'].public_id}/analytics/kpis/cost-accounts"
    return {**books, "client": client, "url": url}


def put(ctx: dict[str, Any], body: dict[str, Any], client: Any = None) -> Any:
    return (client or ctx["client"]).put(ctx["url"], body, content_type="application/json")


def ref(ctx: dict[str, Any], key: str) -> dict[str, str]:
    return {"account": str(ctx[key].public_id)}


@pytest.mark.urls(__name__)
def test_choices_and_empty_mapping(ctx: dict[str, Any]) -> None:
    body = ctx["client"].get(ctx["url"]).json()
    assert (body["fixed"], body["variable"], body["last_change"]) == ([], [], None)
    codes = [a["code"] for a in body["choices"]["accounts"]]
    assert {"6905", "6906", "6908", "6909"} <= set(codes)
    assert "4905" not in codes and "1905" not in codes  # revenue and assets aren't costs
    premises = next(a for a in body["choices"]["accounts"] if a["code"] == "6905")
    assert premises["sub_accounts"] == 1
    assert [g["subtype"] for g in body["choices"]["groups"]] == [
        "cost_of_sales", "operating_expense", "amortisation", "other_expense",
    ]  # fmt: skip


@pytest.mark.urls(__name__)
def test_mapping_saved_audited_and_used_by_the_kpis(ctx: dict[str, Any]) -> None:
    response = put(
        ctx,
        {
            "fixed": [ref(ctx, "premises"), {"subtype": "amortisation"}],
            "variable": [ref(ctx, "freight")],
        },
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert [(r["type"], r["label"]) for r in body["fixed"]] == [
        ("account", "6905 · Premises"), ("group", "Amortization"),
    ]  # fmt: skip
    assert [r["account"]["code"] for r in body["variable"]] == ["6909"]
    assert body["last_change"]["by"]
    with org_context(ctx["org"]):
        created = AuditEvent.objects.filter(action="kpis.kpicostaccount.created")
        assert created.count() == 3
    kpis = evaluate_period(ctx["org"], "inventory", *OCT)["kpis"]
    assert kpis["kpi.inventory.break_even_units"]["value"] == "6"
    # Replace: amortization out, insurance in — premises kept as it was.
    with org_context(ctx["org"]):
        premises_row = KpiCostAccount.objects.get(account=ctx["premises"])
    again = put(ctx, {"fixed": [ref(ctx, "premises"), ref(ctx, "insurance")], "variable": []})
    assert again.status_code == 200, again.content
    with org_context(ctx["org"]):
        live = KpiCostAccount.objects.filter(deleted_at__isnull=True)
        assert sorted(r.account.code for r in live) == ["6905", "6907"]
        assert live.get(account=ctx["premises"]).pk == premises_row.pk
        gone = KpiCostAccount.objects.get(subtype="amortisation")
    assert gone.deleted_at is not None
    with org_context(ctx["org"]):
        events = AuditEvent.objects.filter(object_id=object_id_of(gone)).values_list(
            "action", flat=True
        )
        assert sorted(events) == ["kpis.kpicostaccount.created", "kpis.kpicostaccount.deleted"]


@pytest.mark.urls(__name__)
def test_refusals_name_the_entry_and_save_nothing(ctx: dict[str, Any]) -> None:
    response = put(
        ctx,
        {
            "fixed": [ref(ctx, "sales"), ref(ctx, "freight"), {"subtype": "revenue"}],
            "variable": [ref(ctx, "freight")],
        },
    )
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "kpis.cost_accounts.invalid"
    assert set(body["errors"]) == {"fixed.0", "fixed.2", "variable.0"}
    assert "isn't an expense account" in body["errors"]["fixed.0"]
    assert "already a fixed cost" in body["errors"]["variable.0"]
    with org_context(ctx["org"]):
        assert not KpiCostAccount.objects.exists()


@pytest.mark.urls(__name__)
def test_permissions(ctx: dict[str, Any]) -> None:
    user = User.objects.create_user("emp@maple.ca", name="Employee")
    OrganisationMember.objects.create(organisation=ctx["org"], user=user, role="employee")
    other = Client()
    other.force_login(user)
    assert other.get(ctx["url"]).status_code == 403
    assert put(ctx, {"fixed": []}, client=other).status_code == 403


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.kpis_sweep_urls")
    assert results
    assert [r.problems for r in results if not r.ok] == []
