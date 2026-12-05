"""H-12-T15 — bulk price-list update from a scenario: 1,000 items applied as a background job
with a result per row (changed / skipped with the reason), progress every 50 lines, under 30 s;
the API answers 202 with the job for a scenario over 200 lines and shows the job's rows to its
starter once done."""

from __future__ import annotations

import datetime as dt
import time
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.inventory.pricing_apply import JOB, run_apply_job
from numo9.inventory.pricing_models import PriceScenario, PriceScenarioLine
from numo9.items.models import Item, PriceList, PriceListItem
from numo9.jobs import runtime
from numo9.jobs.models import JobRun
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.pricing_helpers import JAN

pytestmark = pytest.mark.django_db

D = Decimal
N = 1000
JAN4 = dt.date(2027, 1, 4)


@pytest.fixture
def ctx(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    from numo9.tenancy.models import Organisation

    monkeypatch.setattr(
        "numo9.inventory.pricing_apply._today", lambda organisation: dt.date(2026, 12, 1)
    )
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    who = people(org)
    with org_context(org):
        items = Item.objects.bulk_create(
            [
                Item(organisation=org, code=f"IT-{n:04d}", name=f"Item {n}", sales_price=D("10"))
                for n in range(N)
            ]
        )
        retail = PriceList(organisation=org, name="Retail", is_default=True)
        retail.save()
        PriceListItem.objects.bulk_create(
            [
                PriceListItem(organisation=org, price_list=retail, item=i, price=D("10"))
                for i in items
            ]
        )
        # The last item already has a price planned from the effective date: left alone.
        last = PriceListItem.objects.get(price_list=retail, item=items[-1])
        last.valid_to = JAN4 - dt.timedelta(days=1)
        last.save()
        PriceListItem(
            organisation=org, price_list=retail, item=items[-1], price=D("12"), valid_from=JAN4
        ).save()
        scenario = PriceScenario(
            organisation=org, name="Catalogue +10 %", baseline_from=JAN, baseline_to=JAN,
            price_list=retail, created_by=who["owner"],
        )  # fmt: skip
        scenario.save()
        PriceScenarioLine.objects.bulk_create(
            [
                PriceScenarioLine(
                    organisation=org,
                    scenario=scenario,
                    item=item,
                    current_price=D("10"),
                    change_value=D("10"),
                    # Ten items keep their price (skipped as unchanged).
                    projected_price=D("10") if n < 10 else D("10.99"),
                )  # fmt: skip
                for n, item in enumerate(items)
            ]
        )
    client = Client()
    client.force_login(who["owner"])
    return {
        "org": org, "owner": who["owner"], "adviser": who["adviser"], "items": items,
        "retail": retail, "scenario": scenario, "client": client,
        "base": f"/api/v1/o/{org.public_id}/inventory/price-scenarios/{scenario.public_id}",
    }  # fmt: skip


def test_1000_items_apply_with_a_result_per_row_in_under_30_seconds(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    with org_context(org):
        run = JobRun.platform_runs.create(
            organisation=org,
            task_name=JOB,
            created_by=ctx["owner"],
            payload={},
            idempotency_key="tests:bulk-apply",
        )
        token = runtime._current.set(run)
        try:
            started = time.monotonic()
            result = run_apply_job(
                str(ctx["scenario"].public_id), str(ctx["retail"].public_id), "2027-01-04",
                ctx["owner"],
            )  # fmt: skip
            elapsed = time.monotonic() - started
        finally:
            runtime._current.reset(token)
        assert elapsed < 30, elapsed
        assert result["counts"] == {"changed": 989, "new": 0, "skipped": 11, "failed": 0}
        assert len(result["rows"]) == N
        rows = {r["item"]["code"]: r for r in result["rows"]}
        assert rows["IT-0000"]["outcome"] == "skipped" and rows["IT-0000"]["reason"] == (
            "Price unchanged."
        )
        assert rows["IT-0999"]["reason"] == (
            "A price already starts on 2027-01-04: it is left as it is."
        )
        assert rows["IT-0500"] == rows["IT-0500"] | {
            "outcome": "changed", "old_price": "10.00", "new_price": "10.99",
            "old_ends": "2027-01-03",
        }  # fmt: skip
        run.refresh_from_db()
        assert (run.progress_done, run.progress_total) == (N, N)
        assert (
            PriceListItem.objects.filter(price_list=ctx["retail"], valid_from=JAN4).count() == 990
        )
        assert (
            PriceListItem.objects.filter(
                price_list=ctx["retail"], valid_to=JAN4 - dt.timedelta(days=1)
            ).count()
            == 990
        )
        ctx["scenario"].refresh_from_db()
        assert ctx["scenario"].status == "applied"
    # Repeating the job is safe: the scenario is applied, nothing more changes.
    with org_context(org), pytest.raises(Exception, match="only a draft"):
        run_apply_job(
            str(ctx["scenario"].public_id), str(ctx["retail"].public_id), "2027-01-04", ctx["owner"]
        )


def test_the_api_starts_the_job_and_shows_its_rows_to_its_starter(ctx: dict[str, Any]) -> None:
    body = {"price_list": str(ctx["retail"].public_id), "effective_from": "2027-01-04"}
    started = ctx["client"].post(f"{ctx['base']}/apply", body, content_type="application/json")
    assert started.status_code == 202, started.content
    job = started.json()["job"]
    assert job["status"] == "queued" and job["done"] is False
    again = ctx["client"].post(f"{ctx['base']}/apply", body, content_type="application/json")
    assert again.json()["job"]["id"] == job["id"]  # one job per scenario
    with org_context(ctx["org"]):
        run = JobRun.objects.get(public_id=job["id"])
        assert run.payload["scenario"] == str(ctx["scenario"].public_id)
        assert PriceListItem.objects.filter(valid_from=JAN4).count() == 1  # nothing applied yet
        run.result = run_apply_job(
            run.payload["scenario"], run.payload["price_list"], run.payload["effective_from"],
            ctx["owner"],
        )  # fmt: skip
        run.status = "succeeded"
        run.save()
    response = ctx["client"].get(f"{ctx['base']}/apply/{job['id']}")
    assert response.status_code == 200, response.content[:300]
    shown = response.json()
    assert shown["job"]["done"] is True and shown["applied"] is True
    assert shown["counts"]["changed"] == 989 and len(shown["rows"]) == N
    assert shown["audit_batch"]
    other = Client()
    other.force_login(ctx["adviser"])
    assert other.get(f"{ctx['base']}/apply/{job['id']}").status_code in (403, 404)
