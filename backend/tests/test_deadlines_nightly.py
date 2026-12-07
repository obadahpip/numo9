"""O-04-T10 — nightly full regeneration job and its metrics. Acceptance: after a run the
dashboard's metric is visible — ``GET /metrics/deadlines`` (bearer token) serves
``calendar_regen_seconds`` and the changes count, and the Grafana dashboard charts those series."""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

import pytest
from django.test import Client, override_settings

from numo9.deadlines import nightly
from numo9.deadlines.models import Deadline, RegenerationRun
from numo9.deadlines.tasks import NIGHTLY_JOB, regenerate_all_job
from numo9.jobs.runtime import start_job
from numo9.tax.filing_service import switch_frequency
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.deadline_helpers import seeded  # noqa: F401 - fixture
from tests.filing_helpers import registration
from tests.job_helpers import deliver

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("seeded")]

ROOT = Path(__file__).resolve().parents[2]
DASHBOARD = ROOT / "infra/monitoring/grafana/deadlines-dashboard.json"
TOKEN = "scrape-" + "t" * 20  # a test placeholder


def _metric(text: str, name: str) -> float:
    found = re.search(rf"^{re.escape(name)} ([0-9.]+)$", text, re.M)
    assert found, f"{name} missing"
    return float(found.group(1))


@override_settings(NUMO9_METRICS_TOKEN=TOKEN)
def test_nightly_job_records_the_run_and_the_metric_is_visible(
    sent: list[dict[str, Any]],
) -> None:
    reg = registration("Nightly Ltd.")
    with org_context(reg.organisation):
        switch_frequency(reg, "quarterly", dt.date(2026, 1, 1), today=dt.date(2026, 6, 15))
    Organisation.objects.create(name="Cancelled Ltd.", status="cancelled")
    sent.clear()
    start_job(regenerate_all_job)
    [message] = [m for m in sent if m["task"] == NIGHTLY_JOB]
    result = deliver(regenerate_all_job, message)
    assert result["errors"] == 0 and result["changes"] > 0
    assert result["organisations"] == Organisation.objects.exclude(status="cancelled").count()
    run = RegenerationRun.objects.get()
    assert run.finished_at is not None and run.seconds >= 0 and run.changes == result["changes"]
    with org_context(reg.organisation):
        assert Deadline.objects.filter(type="gst_hst_return").exists()

    second = nightly.regenerate_all()  # nothing changed in between
    assert second["changes"] == 0

    browser = Client()
    assert browser.get("/metrics/deadlines").status_code == 404  # no token
    response = browser.get("/metrics/deadlines", headers={"Authorization": f"Bearer {TOKEN}"})
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/plain; version=0.0.4")
    text = response.content.decode()
    assert _metric(text, "calendar_regen_seconds_count") == 2
    latest = RegenerationRun.objects.order_by("-finished_at")[0]
    assert _metric(text, "calendar_regen_last_seconds") == latest.seconds
    assert 'calendar_regen_changes{kind="created"} 0' in text  # the last run changed nothing
    assert _metric(text, "calendar_regen_errors") == 0
    assert re.search(r'^calendar_deadlines\{status="upcoming"\} \d+$', text, re.M)


@override_settings(NUMO9_METRICS_TOKEN="")
def test_metrics_off_without_token() -> None:
    assert Client().get("/metrics/deadlines").status_code == 404


def test_an_organisation_error_is_counted_and_the_run_goes_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from numo9.deadlines import engine

    Organisation.objects.create(name="Fine Ltd.")
    bad = Organisation.objects.create(name="Broken Ltd.")
    real = engine.regenerate

    def flaky(organisation: Any, **kw: Any) -> dict[str, int]:
        if organisation.pk == bad.pk:
            raise RuntimeError("boom")
        return real(organisation, **kw)

    monkeypatch.setattr(engine, "regenerate", flaky)
    result = nightly.regenerate_all()
    assert result["errors"] == 1 and result["organisations"] >= 2


def test_beat_schedule_and_dashboard() -> None:
    from django.conf import settings

    entry = settings.CELERY_BEAT_SCHEDULE[NIGHTLY_JOB]
    assert entry["task"] == NIGHTLY_JOB
    board = json.loads(DASHBOARD.read_text(encoding="utf-8"))
    exprs = " ".join(t["expr"] for panel in board["panels"] for t in panel["targets"])
    for series in (
        "calendar_regen_seconds",
        "calendar_regen_last_seconds",
        "calendar_regen_changes",
        "calendar_regen_errors",
        "calendar_regen_last_run_timestamp_seconds",
        "calendar_deadlines",
    ):
        assert series in exprs
