"""T-05H-T06 — GitHub issues webhook: signature checked (HMAC SHA-256), status synced from the
issue's labels and state to the reporter's request (My requests), triage label changes applied,
issues opened with a form mirrored, audited; replays harmless."""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

import pytest
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.support.models import Source, Status, SupportRequest
from tests.support_helpers import URL, report, reporter, reset_tracker

pytestmark = pytest.mark.django_db
HOOK = "/webhooks/github"
SECRET = "hook-secret-for-tests"  # noqa: S105 — test placeholder


@pytest.fixture(autouse=True)
def _secret(settings: Any) -> Any:
    settings.NUMO9_SUPPORT_GITHUB_WEBHOOK_SECRET = SECRET
    reset_tracker()
    yield
    reset_tracker()


def deliver(payload: dict[str, Any], *, event: str = "issues", secret: str = SECRET) -> Any:
    body = json.dumps(payload).encode()
    signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return Client().post(
        HOOK,
        body,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=signature,
        HTTP_X_GITHUB_EVENT=event,
    )


def issue(number: int, *labels: str, state: str = "open", **extra: Any) -> dict[str, Any]:
    return {
        "number": number,
        "state": state,
        "title": extra.pop("title", "Title"),
        "body": extra.pop("body", ""),
        "html_url": f"https://github.com/numo9/numo9/issues/{number}",
        "labels": [{"name": name} for name in labels],
        "created_at": "2026-12-07T15:00:00Z",
        "closed_at": "2026-12-09T15:00:00Z" if state == "closed" else None,
        **extra,
    }


def test_wrong_or_missing_signature_is_refused() -> None:
    body = json.dumps({"action": "labeled", "issue": issue(1)})
    assert (
        Client()
        .post(HOOK, body, content_type="application/json", HTTP_X_GITHUB_EVENT="issues")
        .status_code
        == 401
    )
    assert deliver({"action": "labeled", "issue": issue(1)}, secret="wrong").status_code == 401  # noqa: S106
    assert not SupportRequest.objects.exists()


def test_not_configured_answers_404(settings: Any) -> None:
    settings.NUMO9_SUPPORT_GITHUB_WEBHOOK_SECRET = ""
    assert deliver({"action": "opened", "issue": issue(1)}).status_code == 404


def test_ping() -> None:
    assert deliver({"zen": "Keep it simple."}, event="ping").json() == {"ok": True}


def test_status_flows_to_my_requests() -> None:
    browser, _, organisation = reporter()
    report(browser, organisation)
    item = SupportRequest.objects.get()
    number = item.github_number
    assert number is not None

    steps = [
        (issue(number, "sev-3", "status/acknowledged"), "acknowledged"),
        (issue(number, "sev-2", "status/acknowledged", "status/in-progress"), "in_progress"),
        (issue(number, "sev-2", "status/fix-released"), "fix_released"),
        (issue(number, "sev-2", "status/fix-released", state="closed"), "closed"),
    ]
    for payload, expected in steps:
        assert deliver({"action": "labeled", "issue": payload}).status_code == 200
        [mine] = browser.get(URL).json()["requests"]
        assert mine["status"] == expected

    item.refresh_from_db()
    assert item.severity == "sev-2"  # triage raised it on GitHub
    assert item.acknowledged_at and item.resolved_at and item.closed_at
    assert item.acknowledged_at <= item.resolved_at
    synced = AuditEvent.platform_events.filter(
        action="support.request.synced", object_id=str(item.public_id)
    )
    assert synced.count() == 4
    # A replay changes nothing and writes nothing.
    deliver({"action": "closed", "issue": steps[-1][0]})
    assert synced.count() == 4
    # Reopened: no longer closed, acknowledgement time kept.
    first_ack = item.acknowledged_at
    deliver({"action": "reopened", "issue": issue(number, "status/in-progress")})
    item.refresh_from_db()
    assert item.status == Status.IN_PROGRESS and item.closed_at is None
    assert item.acknowledged_at == first_ack


def test_issue_opened_with_a_form_is_mirrored() -> None:
    body = (
        "### Severity\n\nSev-1 Critical — posting, payroll, billing, payments or data integrity\n\n"
        "### Module\n\nPayroll\n\n### Organisation\n\nMaple Bakery Inc.\n\n"
        "### Actual result\n\nSIN 046 454 286 appears on the stub"
    )
    answer = deliver(
        {"action": "opened", "issue": issue(77, "type/defect", title="Stub shows SIN", body=body)}
    )
    assert answer.status_code == 200
    item = SupportRequest.objects.get(github_number=77)
    assert item.source == Source.GITHUB and item.severity == "sev-1"
    assert item.module == "payroll" and item.context["organisation"] == "Maple Bakery Inc."
    assert "046 454 286" not in item.description
    assert item.status == Status.RECEIVED


def test_unknown_issue_unlabeled_is_ignored() -> None:
    assert deliver({"action": "unlabeled", "issue": issue(5)}).json()["request"] is None
    assert not SupportRequest.objects.exists()
