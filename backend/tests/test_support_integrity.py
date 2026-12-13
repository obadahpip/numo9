"""T-05H-T13 — nightly integrity check suite: every check ok (or skipped) on consistent books; a
seeded inconsistency (a 0.01 manual journal to a loan account, to an inventory account) is
detected, stored with the organisation and difference, exposed as numo9_integrity_failures for
the alert NUMO9IntegrityCheckFailed and shown on the console; a check that can't run is an
error, never ok; tax-payment statuses are compared with the provider's."""

from __future__ import annotations

from io import StringIO
from typing import Any

import pytest
from django.core.management import CommandError, call_command
from django.test import Client, override_settings
from prometheus_client.parser import text_string_to_metric_families

from numo9.support import integrity
from numo9.support.models import IntegrityRun
from tests.test_platform_lists import staff

pytestmark = pytest.mark.django_db
TOKEN = "scrape-" + "e" * 20  # a test placeholder


def statuses(run: IntegrityRun, org: Any) -> dict[str, str]:
    return {r["check"]: r["status"] for r in run.results if r["org"] == str(org.public_id)}


def metric() -> dict[str, float]:
    with override_settings(NUMO9_METRICS_TOKEN=TOKEN):
        body = Client().get("/metrics/business", HTTP_AUTHORIZATION=f"Bearer {TOKEN}").content
    family = next(
        f
        for f in text_string_to_metric_families(body.decode())
        if f.name == "numo9_integrity_failures"
    )
    return {s.labels["check"]: s.value for s in family.samples}


def test_consistent_loan_books_pass_every_check() -> None:
    from numo9.finance.fixtures import load_fixture

    org = load_fixture()
    run = integrity.run_all([org])
    found = statuses(run, org)
    assert set(found) == set(integrity.CHECKS)
    assert found["loan_schedule"] == "ok" and found["trial_balance"] == "ok"
    assert found["ar_ap_subledger"] == "ok" and found["ar_open_revisions"] == "ok"
    assert found["stripe_clearing"] == "skipped" and found["tax_payment_status"] == "skipped"
    assert run.failures == 0
    assert set(metric().values()) == {0}


def test_seeded_loan_mismatch_is_detected_and_alerted() -> None:
    from numo9.finance.fixtures import load_fixture

    org = load_fixture(inject_mismatch=True)
    run = integrity.run_all([org])
    [failing] = [r for r in run.results if r["status"] == "failed"]
    assert failing["check"] == "loan_schedule" and failing["org"] == str(org.public_id)
    assert failing["difference"] == "0.01"
    assert failing["details"][0]["difference"] in ("0.01", "-0.01")
    assert run.failures == 1 and run.summary["loan_schedule"] == {"failed": 1}
    assert metric()["loan_schedule"] == 1
    body = staff("platform_support").get("/api/v1/platform/support/integrity").json()
    assert body["failures"] == 1 and body["failing"][0]["check"] == "loan_schedule"


def test_seeded_inventory_mismatch_is_detected() -> None:
    from numo9.inventory.fixtures import load_fixture

    org = load_fixture(inject_mismatch=True)
    run = integrity.run_all([org], ["inventory_valuation", "trial_balance"])
    found = statuses(run, org)
    assert found == {"inventory_valuation": "failed", "trial_balance": "ok"}


def test_a_check_that_raises_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    from numo9.finance.fixtures import load_fixture

    org = load_fixture()

    def broken(organisation: Any) -> integrity.Result:
        raise ConnectionError("Stripe unreachable")

    monkeypatch.setitem(integrity.CHECKS, "stripe_clearing", broken)
    run = integrity.run_all([org], ["stripe_clearing"])
    [row] = run.results
    assert row["status"] == "error" and row["details"] == [{"error": "ConnectionError"}]
    assert run.failures == 1


def test_stripe_difference_and_tax_payment_status(monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from numo9.finance.fixtures import load_fixture
    from numo9.payments import reconcile

    org = load_fixture()
    gateway = SimpleNamespace(organisation=org)
    monkeypatch.setattr(reconcile, "connected_gateways", lambda organisation=None: [gateway])
    monkeypatch.setattr(
        reconcile,
        "clearing_report",
        lambda g: {
            "account": "acct_…1234",
            "clearing_balance": "100.00",
            "stripe_before_fees": "97.10",
            "difference": "2.90",
        },
    )
    result = integrity.stripe_clearing(org)
    assert result.status == "failed" and str(result.difference) == "2.90"


def test_command_exit_code() -> None:
    from numo9.finance.fixtures import load_fixture

    org = load_fixture(inject_mismatch=True)
    out = StringIO()
    with pytest.raises(CommandError, match="1 integrity check"):
        call_command("integrity_check", "--org", str(org.public_id), stdout=out)
    assert "FAILED  loan_schedule" in out.getvalue()
    ok = StringIO()
    call_command(
        "integrity_check", "--org", str(org.public_id), "--check", "trial_balance", stdout=ok
    )
    assert "0 failing" in ok.getvalue()


def test_tax_payment_status_against_the_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from numo9.taxproviders import interface
    from tests.taxpayment_helpers import obligation, payment
    from tests.workspace_helpers import client_org

    org = client_org(None, "Maple & Pine Supply Co.")
    agreed = payment(obligation(org), provider_ref="REF-1", status="submitted")
    drifted = payment(
        obligation(org, natural_key="gst_hst:q4", label="Q4"),
        provider_ref="REF-2",
        status="submitted",
    )
    seen = {"REF-1": "submitted", "REF-2": "confirmed"}

    class Fake:
        def status(self, ref: str) -> Any:
            return SimpleNamespace(status=seen[ref])

    monkeypatch.setattr(interface, "get_provider", lambda key: Fake())
    result = integrity.tax_payment_status(org)
    assert result.status == "failed"
    [row] = result.details
    assert row["payment"] == str(drifted.public_id)
    assert (row["numo9"], row["provider_status"]) == ("submitted", "confirmed")
    seen["REF-2"] = "submitted"
    assert integrity.tax_payment_status(org).status == "ok"
    assert agreed.provider_ref == "REF-1"
