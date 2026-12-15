"""T-05H-T36 — monthly warranty report generator: defects by severity, SLA compliance, statutory
updates done / upcoming, adjustments delivered, risks — every section with the month's figures."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import call_command

from numo9.support import warranty
from numo9.support.models import Kind, Severity, Source, Status, SupportRequest, WarrantyAdjustment
from numo9.support.sla import ET
from numo9.support.warranty_report import SECTIONS, warranty_report

pytestmark = pytest.mark.django_db
TEMPLATES = Path(__file__).resolve().parents[2] / "docs" / "runbook" / "hypercare-templates.md"


def at(day: int, hour: int = 10, month: int = 1) -> dt.datetime:
    return dt.datetime(2027, month, day, hour, tzinfo=ET)


def ticket(title: str, severity: str, kind: str = Kind.DEFECT, **fields: object) -> SupportRequest:
    return SupportRequest.objects.create(
        source=Source.GITHUB, kind=kind, severity=severity, title=title, **fields
    )


def test_report_has_every_section_with_the_months_figures() -> None:
    # Sev-2 defect acknowledged in 1 business hour, resolved in time.
    ticket(
        "Bill approval stuck", Severity.SEV_2, reported_at=at(5), acknowledged_at=at(5, 11),
        resolved_at=at(6), closed_at=at(7), status=Status.CLOSED,
    )  # fmt: skip
    # Sev-1 still open at month end, never acknowledged: a risk and a breach.
    ticket("Pay run total wrong", Severity.SEV_1, reported_at=at(28))
    ticket("Label typo", Severity.SEV_4, reported_at=at(12), acknowledged_at=at(12, 11))
    ticket(
        "Statutory update: January 2027 year change", Severity.SEV_3, kind=Kind.STATUTORY_UPDATE,
        reported_at=at(1, month=1), resolved_at=at(4), status=Status.CLOSED, closed_at=at(4),
    )  # fmt: skip
    done = WarrantyAdjustment.objects.create(
        title="Sort invoices by due date", module="sales", schedule_a_item="D-03",
        requested_by="Client", requested_on=dt.date(2027, 1, 3),
    )  # fmt: skip
    warranty.triage(done, refines_existing=True, effort_hours=Decimal("2"))
    warranty.decide(
        done, "adjustment", decided_by="GMA lead", target_release="1.6.0",
        today=dt.date(2027, 1, 8),
    )  # fmt: skip
    warranty.delivered(done, release="1.6.0", today=dt.date(2027, 1, 20))
    WarrantyAdjustment.objects.create(
        title="New dashboard card", module="reports", schedule_a_item="K-05",
        requested_by="Client", requested_on=dt.date(2027, 1, 25),
    )  # fmt: skip

    text = warranty_report(dt.date(2027, 1, 1), warranty_month="2")

    assert text.startswith("# Monthly warranty report — January 2027 (warranty month 2)")
    positions = [text.index(f"## {s}") for s in SECTIONS]
    assert positions == sorted(positions)
    assert "| Sev-1 | 1 | 0 | 1 |" in text
    assert "| Sev-2 | 1 | 1 | 0 |" in text
    assert "| Total | 3 | 1 | 2 |" in text
    assert "Acknowledged within 1 business day | 50.0 % (2 of 4)" in text
    assert "Statutory update: January 2027 year change" in text
    assert "July 2027" not in text and "Q2 2027 quarterly statutory review" in text
    assert "| WA-" in text and "Sort invoices by due date" in text and "1.6.0" in text
    assert "Open Sev-1 ticket" in text and "Pay run total wrong" in text
    assert "waiting for a decision" in text and "New dashboard card" in text


def test_command_and_template(tmp_path: Path) -> None:
    out = tmp_path / "report.md"
    call_command("warranty_report", "--month", "2027-02", "--out", str(out), stdout=StringIO())
    text = out.read_text()
    for section in SECTIONS:
        assert f"## {section}" in text
    assert "{ #monthly-warranty-report }" in TEMPLATES.read_text(encoding="utf-8")
