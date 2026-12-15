"""T-05H-T16 — the daily hypercare log generator: for a (staging-like) day with tickets, an
alert, an integrity run and exceptions-engine findings, the generated log contains every section
of the template with the day's figures; an empty day still has every section."""

from __future__ import annotations

import datetime as dt
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import call_command

from numo9.assurance.models import ExceptionFinding
from numo9.ops.models import Incident
from numo9.support import integrity
from numo9.support.daily_log import SECTIONS, daily_log
from numo9.support.models import IntegrityRun, Kind, Severity, Source, Status, SupportRequest
from numo9.support.sla import ET
from numo9.tenancy.context import org_context
from tests.workspace_helpers import client_org

pytestmark = pytest.mark.django_db
DAY = dt.date(2026, 11, 10)
TEMPLATES = Path(__file__).resolve().parents[2] / "docs" / "runbook" / "hypercare-templates.md"


def at(hour: int, minute: int = 0, day: dt.date = DAY) -> dt.datetime:
    return dt.datetime.combine(day, dt.time(hour, minute), tzinfo=ET)


def test_generated_log_has_every_section_with_the_days_figures() -> None:
    org = client_org(None, "Maple Bakery Inc.")
    SupportRequest.objects.create(
        source=Source.IN_APP, kind=Kind.DEFECT, severity=Severity.SEV_2,
        title="Pay stub PDF slow", module="payroll", reported_at=at(9, 40),
    )  # fmt: skip
    SupportRequest.objects.create(
        source=Source.GITHUB, kind=Kind.DEFECT, severity=Severity.SEV_3, title="Filter not saving",
        reported_at=at(10, day=DAY - dt.timedelta(days=6)), status=Status.FIX_RELEASED,
        acknowledged_at=at(11, day=DAY - dt.timedelta(days=6)), resolved_at=at(14),
    )  # fmt: skip
    Incident.objects.create(
        fingerprint="f1", alertname="NUMO9PostingErrors", severity="critical", service="ledger",
        status="resolved", started_at=at(9, 50), ended_at=at(10, 5), last_notified_at=at(10, 5),
        runbook="RB-02",
    )  # fmt: skip
    run = integrity.run_all([org], ["trial_balance"])
    IntegrityRun.objects.filter(pk=run.pk).update(started_at=at(4, 17), finished_at=at(4, 20))
    with org_context(org):
        ExceptionFinding.objects.create(
            organisation=org, rule_code="DUPLICATE_PAYMENT", severity="critical",
            subject_type="x", subject_id="1", fingerprint="fp1", first_seen=at(8),
        )  # fmt: skip

    text = daily_log(DAY, [org], window="1", number="1", now=at(16))

    assert text.startswith("# Hypercare daily log — window 1, day 1 — 2026-11-10")
    positions = [text.index(f"## {section}") for section in SECTIONS]
    assert positions == sorted(positions)
    assert "| Tickets reported today | 1 |" in text
    assert "| Tickets resolved today | 1 |" in text
    assert "Sev-2 1" in text and "Pay stub PDF slow" in text
    assert "NUMO9PostingErrors" in text and "RB-02" in text
    assert "trial_balance" in text and "| Nightly integrity | all green |" in text
    assert "| Maple Bakery Inc. | 1 | 0 | 0 | 1 | DUPLICATE_PAYMENT |" in text
    assert "| Exceptions engine — open critical | 1 |" in text


def test_empty_day_still_has_every_section(tmp_path: Path) -> None:
    out = tmp_path / "log.md"
    call_command(
        "hypercare_daily_log", "--date", "2026-11-11", "--out", str(out), stdout=StringIO()
    )
    text = out.read_text()
    for section in SECTIONS:
        assert f"## {section}" in text
    assert "No integrity run yet." in text or "Run " in text


def test_template_lists_the_generated_sections() -> None:
    template = TEMPLATES.read_text(encoding="utf-8")
    for section in SECTIONS:
        assert section.split(". ", 1)[1].split(" ")[0] in template
    for anchor in ("#daily-log", "#incident-report", "#pir", "#release-notes", "#closing-log"):
        assert "{ " + anchor + " }" in template
