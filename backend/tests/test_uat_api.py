"""T-02-T03 — UAT sheet API and permissions (``uat.test``, ``uat.sign``).

Acceptance: a tester cannot sign; the decision-maker can. Also: the sheet doesn't exist (404)
for anyone without a platform role; passed only with evidence, failed only with a defect link,
blocked only with a reason; tester and time recorded and audited; a signed run is read-only;
signing needs every row's result and, with failures, the minor-defect list (Agreement 7.5); the
deemed-acceptance date is the 10th business day after delivery (7.4).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.uat.models import UATRow, UATRun
from tests.test_platform_lists import staff
from tests.workspace_helpers import user

pytestmark = pytest.mark.django_db(transaction=True)
API = "/api/v1/platform/uat"
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


@pytest.fixture
def run() -> UATRun:
    made = UATRun.objects.create(
        name="Phase 5 UAT", phase=5, environment_url="https://staging.numo9.ca"
    )
    for n, (ref, component, kind) in enumerate(
        [("D-03b-AC1", "D", "criterion"), ("D-03b-AC2", "D", "criterion"), ("gap-27", "GAP", "gap")]
    ):
        UATRow.objects.create(
            run=made,
            ref=ref,
            component=component,
            deliverable="D-03b" if kind == "criterion" else "",
            kind=kind,
            criterion=f"criterion {ref}",
            position=n,
            deep_link="/sales/invoices" if n == 0 else "",
        )
    return made


def _row(run: UATRun, ref: str) -> UATRow:
    return run.rows.get(ref=ref)


def _patch(client: Client, row: UATRow, **body: Any) -> Any:
    return client.patch(f"{API}/rows/{row.public_id}", body, content_type="application/json")


def _text(client: Client, row: UATRow, text: str = "AR −113.00 on the aging") -> Any:
    response = client.post(
        f"{API}/rows/{row.public_id}/evidence", {"text": text}, content_type="application/json"
    )
    assert response.status_code == 201, response.content
    return response.json()


def test_only_platform_uat_roles_see_the_sheet(run: UATRun) -> None:
    outsider = Client()
    outsider.force_login(user("dana@maple.ca"))
    assert outsider.get(f"{API}/runs").status_code == 403  # no uat.test (no platform role)
    support = staff("platform_support")
    assert support.get(f"{API}/runs").status_code == 403
    tester = staff("uat_tester")
    body = tester.get(f"{API}/runs").json()
    assert body["runs"][0]["progress"] == {
        "total": 3,
        "not_started": 3,
        "passed": 0,
        "failed": 0,
        "blocked": 0,
    }
    detail = tester.get(f"{API}/runs/{run.public_id}").json()
    assert [r["ref"] for r in detail["rows"]] == ["D-03b-AC1", "D-03b-AC2", "gap-27"]
    assert detail["rows"][0]["deep_link"] == "https://staging.numo9.ca/sales/invoices"
    assert detail["can_sign"] is False
    assert [c["component"] for c in detail["components"]] == ["D", "GAP"]
    filtered = tester.get(f"{API}/runs/{run.public_id}?component=GAP").json()
    assert [r["ref"] for r in filtered["rows"]] == ["gap-27"]


def test_row_rules(run: UATRun) -> None:
    tester = staff("uat_tester")
    first = _row(run, "D-03b-AC1")
    refused = _patch(tester, first, status="passed")
    assert refused.status_code == 400 and refused.json()["code"] == "uat.row.evidence_required"
    _text(tester, first)
    passed = _patch(tester, first, status="passed", notes="101-1 created")
    assert passed.status_code == 200, passed.content
    assert passed.json()["tester"]["name"] and passed.json()["tested_at"]
    assert passed.json()["evidence"][0]["kind"] == "text"

    second = _row(run, "D-03b-AC2")
    failed = _patch(tester, second, status="failed")
    assert failed.json()["code"] == "uat.row.defect_required"
    defect = "https://github.com/gma/numo9/issues/41"
    assert _patch(tester, second, status="failed", defect_url=defect).status_code == 200
    gap = _row(run, "gap-27")
    assert _patch(tester, gap, status="blocked").json()["code"] == "uat.row.reason_required"
    blocked = _patch(tester, gap, status="blocked", blocked_reason="client_input")
    assert blocked.json()["blocked_reason"] == "client_input"
    back = _patch(tester, gap, status="not_started")
    assert back.json()["tester"] is None and back.json()["blocked_reason"] == ""

    event = (
        AuditEvent.platform_events.filter(action="uat.row.updated").order_by("created_at").first()
    )
    assert event is not None and event.organisation_id is None
    assert event.changes["status"] == ["not_started", "passed"]
    # the last piece of evidence of a passed row can't be removed
    evidence = first.evidence.get()
    removed = tester.delete(f"{API}/evidence/{evidence.public_id}")
    assert removed.status_code == 400 and removed.json()["code"] == "uat.row.evidence_required"


def test_file_evidence(run: UATRun, s3: str) -> None:
    tester = staff("uat_tester")
    row = _row(run, "D-03b-AC1")
    upload = SimpleUploadedFile("invoice-101-1.pdf", PDF, content_type="application/pdf")
    response = tester.post(f"{API}/rows/{row.public_id}/evidence", {"file": upload})
    assert response.status_code == 201, response.content
    body = response.json()
    assert (body["kind"], body["filename"], body["content_type"]) == (
        "file",
        "invoice-101-1.pdf",
        "application/pdf",
    )
    stored = row.evidence.get()
    assert stored.file_key.startswith(f"uat/{run.public_id}/D-03b-AC1/")
    opened = tester.get(f"{API}/evidence/{stored.public_id}/file")
    assert opened.status_code == 302 and "invoice-101-1.pdf" in opened["Location"]
    fake = SimpleUploadedFile("shot.png", b"MZ\x90\x00 not an image", content_type="image/png")
    refused = tester.post(f"{API}/rows/{row.public_id}/evidence", {"file": fake})
    assert refused.status_code == 400 and refused.json()["code"] == "uat.evidence.type"
    empty = tester.post(
        f"{API}/rows/{row.public_id}/evidence", {"text": " "}, content_type="application/json"
    )
    assert empty.json()["code"] == "uat.evidence.empty"


def test_tester_cannot_sign_decision_maker_can(run: UATRun) -> None:
    tester = staff("uat_tester")
    boss = staff("uat_decision_maker")
    sign = f"{API}/runs/{run.public_id}/sign"
    body = {"name": "Jane Client", "decision": "signed"}
    denied = tester.post(sign, body, content_type="application/json")
    assert denied.status_code == 403 and denied.json()["code"] == "permission.denied"
    not_ready = boss.post(sign, body, content_type="application/json")
    assert not_ready.json()["code"] == "uat.sign.not_ready"

    for ref in ("D-03b-AC1", "D-03b-AC2"):
        _text(tester, _row(run, ref))
        assert _patch(tester, _row(run, ref), status="passed").status_code == 200
    _patch(
        tester,
        _row(run, "gap-27"),
        status="failed",
        defect_url="https://github.com/gma/numo9/issues/42",
    )
    assert boss.get(f"{API}/runs/{run.public_id}").json()["can_sign"] is True
    defects = boss.post(sign, body, content_type="application/json")
    assert defects.json()["code"] == "uat.sign.open_defects"
    no_list = boss.post(
        sign, {"name": "Jane Client", "decision": "accepted_minor"}, content_type="application/json"
    )
    assert no_list.json()["code"] == "uat.sign.minor_list_required"
    unnamed = boss.post(sign, {"name": " ", "decision": "signed"}, content_type="application/json")
    assert unnamed.json()["code"] == "uat.sign.name_required"
    signed = boss.post(
        sign,
        {"name": "Jane Client", "decision": "accepted_minor", "minor_defects": "#42 label typo"},
        content_type="application/json",
    )
    assert signed.status_code == 200, signed.content
    result = signed.json()
    assert (result["status"], result["signed_name"]) == ("accepted_minor", "Jane Client")
    assert result["signed_by"]["name"] and result["signed_at"]
    assert AuditEvent.platform_events.filter(action="uat.run.signed").count() == 1
    # signed → read-only
    locked = _patch(tester, _row(run, "gap-27"), notes="late")
    assert locked.status_code == 409 and locked.json()["code"] == "uat.run.signed"
    again = boss.post(sign, body, content_type="application/json")
    assert again.status_code == 409


def test_signed_when_all_passed_or_waiting_for_client(run: UATRun) -> None:
    tester = staff("uat_tester")
    boss = staff("uat_decision_maker")
    for ref in ("D-03b-AC1", "D-03b-AC2"):
        _text(tester, _row(run, ref))
        _patch(tester, _row(run, ref), status="passed")
    _patch(tester, _row(run, "gap-27"), status="blocked", blocked_reason="client_input")
    signed = boss.post(
        f"{API}/runs/{run.public_id}/sign",
        {"name": "Jane Client", "decision": "signed"},
        content_type="application/json",
    )
    assert signed.status_code == 200 and signed.json()["status"] == "signed"


def test_delivery_date_and_deemed_acceptance(run: UATRun) -> None:
    tester = staff("uat_tester")
    boss = staff("uat_decision_maker")
    url = f"{API}/runs/{run.public_id}"
    assert (
        tester.patch(
            url, {"delivered_at": "2026-12-01"}, content_type="application/json"
        ).status_code
        == 403
    )
    response = boss.patch(url, {"delivered_at": "2026-12-01"}, content_type="application/json")
    assert response.status_code == 200, response.content
    # Tue 1 Dec 2026 + 10 business days (weekends skipped) → Tue 15 Dec 2026
    assert response.json()["deemed_acceptance_on"] == dt.date(2026, 12, 15).isoformat()
