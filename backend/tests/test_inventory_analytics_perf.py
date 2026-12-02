"""H-09-T12 — the performance fixture and its timing harness, on a small scale: seed_sales_facts
writes the requested lines over two years for 500 items (services without cost), is idempotent,
and time_rankings runs every request of the k6 script through the API and enforces the budget.
The 100,000-line measurement itself runs outside the test suite (``make perf-sku-rankings``, or
``manage.py time_rankings --check`` without k6)."""

from __future__ import annotations

import io

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.models import Count, Max, Min, Sum

from numo9.inventory.analytics_models import SalesFactState, SalesItemFact
from numo9.inventory.management.commands.seed_sales_facts import ORG_NAME
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db


def test_seed_and_timing_harness() -> None:
    out = io.StringIO()
    call_command("seed_sales_facts", lines=2000, force=True, stdout=out)
    org = Organisation.objects.get(name=ORG_NAME)
    with org_context(org):
        facts = SalesItemFact.objects.aggregate(
            n=Count("id"), items=Count("item", distinct=True), first=Min("date"), last=Max("date")
        )
        services = SalesItemFact.objects.filter(item_type="service").aggregate(c=Sum("cogs_base"))
        assert SalesFactState.objects.get().rows == 2000
    assert facts["n"] == 2000 and facts["items"] == 500
    assert (facts["last"] - facts["first"]).days == 729
    assert services["c"] == 0
    call_command("seed_sales_facts", lines=2000, force=True, stdout=out)  # idempotent
    assert "already seeded" in out.getvalue()
    report = io.StringIO()
    call_command("time_rankings", runs=1, check=True, stdout=report)
    assert "rankings" in report.getvalue() and "item_analytics" in report.getvalue()
    with pytest.raises(CommandError, match="budget"):
        call_command("time_rankings", runs=1, check=True, budget_ms=0.001, stdout=io.StringIO())
