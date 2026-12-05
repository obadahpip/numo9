"""H-13-T13 — the KPI-grid performance fixture and its timing harness, on a small scale:
seed_kpi_books gives the analytics seed organisation (seed_sales_facts + seed_stock_movements) its
ledger — weekly sales entries from the facts, rent, freight — and the cost-account mapping, and is
idempotent; time_kpis runs the k6 script's requests through the API cold and warm and enforces the
budget. The large measurement runs outside the test suite (``make perf-kpi-dashboard``, or
``manage.py time_kpis --check`` without k6)."""

from __future__ import annotations

import io

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from numo9.kpis.models import KpiCostAccount
from numo9.ledger.models import JournalEntry
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db


def test_seed_and_timing_harness() -> None:
    out = io.StringIO()
    call_command("seed_sales_facts", lines=2000, force=True, stdout=out)
    call_command("seed_stock_movements", force=True, history_days=30, stdout=out)
    call_command("seed_kpi_books", force=True, weeks=12, stdout=out)
    org = Organisation.objects.get(name="Analytics Seed Supply Co.")
    with org_context(org):
        assert JournalEntry.objects.count() >= 12
        assert KpiCostAccount.objects.count() == 3
    call_command("seed_kpi_books", force=True, stdout=out)  # idempotent
    assert "already seeded" in out.getvalue()
    report = io.StringIO()
    call_command("time_kpis", runs=1, check=True, stdout=report)
    text = report.getvalue()
    for kind in ("grid cold", "grid warm", "detail cold", "export warm"):
        assert kind in text
    assert "KPIs with a value in the grid: 9 of 9" in text
    with pytest.raises(CommandError, match="budget"):
        call_command("time_kpis", runs=1, check=True, budget_ms=0.001, stdout=io.StringIO())
