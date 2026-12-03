"""H-10-T11 — the movement-analysis performance fixture and its timing harness, on a small scale:
seed_stock_movements gives the best-sellers seed organisation (seed_sales_facts) a receipt every
30 days per tracked item × location and an issue per sales line, builds the daily snapshots and is
idempotent; time_movement runs every request of the k6 script through the API and enforces the
budget. The large measurement runs outside the test suite (``make perf-movement-analysis``, or
``manage.py time_movement --check`` without k6)."""

from __future__ import annotations

import io

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.models import Count, Sum

from numo9.inventory.analytics_models import SnapshotState, StockDailySnapshot
from numo9.inventory.management.commands.seed_sales_facts import ORG_NAME
from numo9.inventory.models import StockMovement
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db


def test_seed_and_timing_harness() -> None:
    out = io.StringIO()
    call_command("seed_sales_facts", lines=2000, force=True, stdout=out)
    call_command("seed_stock_movements", force=True, history_days=30, stdout=out)
    org = Organisation.objects.get(name=ORG_NAME)
    with org_context(org):
        kinds = dict(StockMovement.objects.values_list("type").annotate(n=Count("id")).order_by())
        pairs = StockMovement.objects.values("item", "location").distinct().count()
        snapshots = StockDailySnapshot.objects.aggregate(n=Count("date"), qty=Sum("qty"))
        state = SnapshotState.objects.get()
    assert kinds["receipt"] == 400 * 2 * 25  # tracked items × locations × every 30 days
    assert 0 < kinds["issue"] <= 2000  # one per sales line of a tracked item
    assert pairs == 800
    assert snapshots["n"] > 0 and (state.last_date - state.first_date).days == 29
    call_command("seed_stock_movements", force=True, stdout=out)  # idempotent
    assert "stock already seeded" in out.getvalue()
    report = io.StringIO()
    call_command("time_movement", runs=1, check=True, stdout=report)
    assert "movement" in report.getvalue() and "export" in report.getvalue()
    assert "item × location rows analysed: 800" in report.getvalue()
    with pytest.raises(CommandError, match="budget"):
        call_command("time_movement", runs=1, check=True, budget_ms=0.001, stdout=io.StringIO())
