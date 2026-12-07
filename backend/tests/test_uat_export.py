"""T-02-T05 — sign-off block + XLSX/PDF export of the sheet with its evidence index.

Acceptance: export equals screen (same rows, same order, same filters as the run detail the
screen shows); the PDF includes the signature (typed name, date, decision, minor defects) and the
evidence index; every export audited.
"""

from __future__ import annotations

import io

import pytest
from django.utils import timezone
from openpyxl import load_workbook
from pypdf import PdfReader

from numo9.audit.models import AuditEvent
from numo9.uat.models import UATEvidence, UATRow, UATRun
from tests.test_platform_lists import staff
from tests.workspace_helpers import user

pytestmark = pytest.mark.django_db(transaction=True)
API = "/api/v1/platform/uat"


def _sheet() -> UATRun:
    run = UATRun.objects.create(name="Phase 5 UAT", phase=5)
    tester = user("rana@profitex.ca", name="Rana Tester")
    now = timezone.now()
    specs = [
        ("D-03b-AC1", "D", "passed", ""),
        ("D-03b-AC2", "D", "failed", "https://github.com/obadahpip/numo9/issues/41"),
        ("F-01-AC1", "F", "not_started", ""),
        ("gap-27", "GAP", "passed", ""),
    ]
    for n, (ref, component, status, defect) in enumerate(specs):
        row = UATRow.objects.create(
            run=run,
            ref=ref,
            component=component,
            deliverable="" if component == "GAP" else ref.rsplit("-AC", 1)[0],
            kind="gap" if component == "GAP" else "criterion",
            criterion=f"criterion of {ref}",
            position=n * 10,
            status=status,
            tester=tester if status != "not_started" else None,
            tested_at=now if status != "not_started" else None,
            defect_url=defect,
        )
        if status == "passed":
            UATEvidence.objects.create(
                row=row, kind="text", text=f"AR changed on {ref}", created_by=tester
            )
    UATEvidence.objects.create(
        row=run.rows.get(ref="gap-27"),
        kind="file",
        file_key="uat/x/gap-27/a/bank.png",
        filename="bank.png",
        sha256="ab" * 32,
        created_by=tester,
    )
    return run


def test_xlsx_equals_screen_with_evidence_index_and_signoff() -> None:
    run = _sheet()
    tester = staff("uat_tester")
    screen = tester.get(f"{API}/runs/{run.public_id}?status=passed&status=failed").json()
    response = tester.get(f"{API}/runs/{run.public_id}/export/xlsx?status=passed&status=failed")
    assert response.status_code == 200, response.content
    assert response["Content-Disposition"] == 'attachment; filename="uat-phase-5-uat.xlsx"'
    book = load_workbook(io.BytesIO(response.content))
    assert book.sheetnames == ["Sheet", "Evidence index", "Sign-off"]
    sheet = list(book["Sheet"].iter_rows(values_only=True))
    assert sheet[0][:4] == ("Component", "Ref", "Criterion", "Result")
    assert [line[1] for line in sheet[1:]] == [row["ref"] for row in screen["rows"]]
    assert [line[1] for line in sheet[1:]] == ["D-03b-AC1", "D-03b-AC2", "gap-27"]
    assert sheet[2][3] == "Failed" and sheet[2][6].endswith("/issues/41")
    assert sheet[1][7] == "E-001" and sheet[3][7] == "E-002, E-003"
    index = list(book["Evidence index"].iter_rows(values_only=True))
    assert [line[:3] for line in index[1:]] == [
        ("E-001", "D-03b-AC1", "Pasted text"),
        ("E-002", "gap-27", "Pasted text"),
        ("E-003", "gap-27", "File"),
    ]
    assert index[3][3] == "bank.png" and index[3][4] == "ab" * 32
    signoff = dict(book["Sign-off"].iter_rows(values_only=True))
    assert signoff["Decision"] == "In progress" and signoff["Rows in this export"] == "3"
    event = AuditEvent.platform_events.get(action="uat.run.exported")
    assert event.meta["format"] == "xlsx" and event.meta["rows"] == 3


def test_pdf_includes_signature_and_index() -> None:
    run = _sheet()
    boss = staff("uat_decision_maker")
    row = run.rows.get(ref="F-01-AC1")
    row.status, row.blocked_reason = "blocked", "client_input"
    row.tester, row.tested_at = user("x@profitex.ca"), timezone.now()
    row.save()
    signed = boss.post(
        f"{API}/runs/{run.public_id}/sign",
        {"name": "Jane Client", "decision": "accepted_minor", "minor_defects": "#41 label typo"},
        content_type="application/json",
    )
    assert signed.status_code == 200, signed.content
    response = boss.get(f"{API}/runs/{run.public_id}/export/pdf")
    assert response.status_code == 200 and response["Content-Type"] == "application/pdf"
    reader = PdfReader(io.BytesIO(response.content))
    text = " ".join(page.extract_text() for page in reader.pages)
    assert "UAT sign-off sheet" in text
    for ref in ("D-03b-AC1", "D-03b-AC2", "F-01-AC1", "gap-27", "E-003", "bank.png"):
        assert ref in text
    assert "Signed by Jane Client" in text and "#41 label typo" in text
    assert "Accepted with minor defects listed" in text
    assert float(reader.pages[0].mediabox.width) == 612  # Letter


def test_unsigned_pdf_has_signature_lines_and_bad_format_is_404() -> None:
    run = _sheet()
    tester = staff("uat_tester")
    response = tester.get(f"{API}/runs/{run.public_id}/export/pdf?component=F")
    text = " ".join(p.extract_text() for p in PdfReader(io.BytesIO(response.content)).pages)
    assert "Not signed yet" in text and "F-01-AC1" in text and "D-03b-AC1" not in text
    assert tester.get(f"{API}/runs/{run.public_id}/export/csv").status_code == 404
