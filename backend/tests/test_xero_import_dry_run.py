"""T-01-T29 — dry-run engine: loaders run inside a transaction that is rolled back (a savepoint
per type) — 0 business rows written (row counts before / after) — and the report keeps would
create / update / skip / reject counts, totals and the projected trial balance; a failing loader
is reported without stopping the others; rejects block the import."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.contacts.models import Contact
from numo9.ledger.models import Account
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.xero_import import refs
from numo9.xero_import.dryrun import LoaderReport, register_loader, run_dry_run, unregister_loader
from numo9.xero_import.models import ImportBatch
from numo9.xero_import.review import build_decisions
from tests.contact_helpers import contact
from tests.journal_helpers import people
from tests.xero_import_helpers import fixture_batch

pytestmark = pytest.mark.django_db


@pytest.fixture
def batch() -> ImportBatch:
    org = Organisation.objects.create(name="Refined Interiors Inc.")
    made: ImportBatch = fixture_batch(
        org,
        {
            "chart_of_accounts": None,
            "contacts": None,
            "sales_invoices": None,
            "manual_journals": None,
            "trial_balance": None,
            "account_transactions": None,
        },
    )
    return made


@pytest.fixture
def writing_loader() -> Any:
    """A loader that really writes contacts and an account (as T-01-T31 / T32 will)."""

    def run(batch: ImportBatch, context: dict[str, Any]) -> LoaderReport:
        report = LoaderReport("contacts")
        for n in range(3):
            contact(batch.organisation, f"Dry contact {n}")
            report.add("create")
        Account.objects.create(
            organisation=batch.organisation,
            code="9999",
            name_i18n={"en-ca": "Dry"},
            type="expense",
            subtype="operating_expense",
        )
        return report

    def broken(batch: ImportBatch, context: dict[str, Any]) -> LoaderReport:
        contact(batch.organisation, "Half-written")
        raise RuntimeError("tax table missing")

    from numo9.xero_import import dryrun

    saved = dict(dryrun.LOADERS)  # the real loaders come back afterwards
    dryrun.LOADERS.clear()
    register_loader("contacts", ["contacts"], 20, run)
    register_loader("items", ["items"], 30, broken)
    yield
    unregister_loader("contacts")
    unregister_loader("items")
    dryrun.LOADERS.update(saved)


def test_dry_run_writes_no_business_rows(batch: ImportBatch, writing_loader: Any) -> None:
    with org_context(batch.organisation):
        before = (Contact.objects.count(), Account.objects.count())
        report = run_dry_run(batch)
        assert (Contact.objects.count(), Account.objects.count()) == before == (0, 0)
        by_type = {r["name"]: r for r in report["by_type"]}
        assert by_type["contacts"]["counts"]["create"] == 3 and not by_type["contacts"]["planned"]
        assert by_type["items"]["counts"]["reject"] == 1  # the failure, rolled back and reported
        assert "tax table missing" in by_type["items"]["rejects"][0]["reason"]
        assert report["can_import"] is False
        batch.refresh_from_db()
        assert batch.status == "dry_run" and batch.stats["dry_run"]["counts"] == report["counts"]


@pytest.fixture
def planner_only() -> Any:
    """Types with no loader are planned from their rows: the real loaders (T-01-T31 …) are
    set aside for this test so the planner itself is what runs."""
    from numo9.xero_import import dryrun

    saved = dict(dryrun.LOADERS)
    dryrun.LOADERS.clear()
    yield
    dryrun.LOADERS.update(saved)


def test_planned_counts_totals_and_projected_tb(batch: ImportBatch, planner_only: Any) -> None:
    with org_context(batch.organisation):
        build_decisions(batch)
        report = run_dry_run(batch)
        by_type = {r["name"]: r for r in report["by_type"]}
        assert by_type["chart_of_accounts"]["counts"]["create"] == 142
        assert by_type["sales_invoices"]["counts"] == {
            "create": 5,
            "update": 0,
            "skip": 1,
            "reject": 0,
        }
        assert by_type["manual_journals"]["counts"]["create"] == 2  # journals #1 and #2
        assert by_type["account_transactions"]["counts"]["skip"] == 4  # section / total rows
        assert report["totals"]["manual_journals"] == "994.17"
        tb = report["projected_tb"]
        assert (tb["debit"], tb["credit"], tb["difference"]) == ("994.17", "994.17", "0.00")
        assert {line["code"] for line in tb["lines"]} == {"1000", "5515", "5590", "5920"}
        assert report["can_import"] is True
        # Already imported (an ExternalRef): a re-import updates instead of creating.
        made = contact(batch.organisation, "Lakeshore Paddle Club")
        refs.link(made, "contact", "c1a7e0f2-0001-4b9a-9d1e-1a2b3c4d5e01")
        again = {r["name"]: r for r in run_dry_run(batch)["by_type"]}
        assert again["contacts"]["counts"]["update"] == 1
        assert Decimal(report["totals"]["sales_invoices"]) > 0


def test_api(batch: ImportBatch) -> None:
    client = Client()
    client.force_login(people(batch.organisation)["owner"])
    url = f"/api/v1/o/{batch.organisation.public_id}/imports/xero/batches/{batch.public_id}/dry-run"
    assert client.get(url).status_code == 404
    ran = client.post(url)
    assert ran.status_code == 200 and ran.json()["counts"]["create"] > 0
    assert client.get(url).json()["counts"] == ran.json()["counts"]
