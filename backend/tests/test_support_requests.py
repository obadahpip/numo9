"""T-05H-T05 — Report a problem API: POST /api/v1/support/requests stores the request with its
automatic context (route, organisation, role, app version, last error ID), an optional screenshot
in A-06 storage, and creates the GitHub issue through the tracker interface (the memory fake —
no network). SIN, bank account and card numbers are redacted before anything is stored or sent.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.files.storage import open_object
from numo9.support import services
from numo9.support.models import SupportRequest, SyncState
from numo9.support.redaction import scrub_request_text
from numo9.support.tracker import memory_tracker
from tests.support_helpers import CARD, SIN, URL, png, report, reporter, reset_tracker
from tests.workspace_helpers import client_org, user

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _tracker() -> Any:
    reset_tracker()
    yield
    reset_tracker()


def test_request_creates_issue_with_context() -> None:
    browser, person, organisation = reporter()

    answer = report(browser, organisation, module="sales")

    assert answer.status_code == 201, answer.content
    body = answer.json()
    assert body["status"] == "received" and body["severity"] == "sev-3"
    assert body["kind"] == "defect" and body["on_github"] is True
    item = SupportRequest.objects.get(public_id=body["id"])
    assert item.reporter == person and item.organisation == organisation
    assert item.context["route"] == "/o/x/sales/invoices/new"
    assert item.context["app_version"] == "1.4.2"
    assert item.context["last_error_id"] == "web-0123456789abcdef"
    assert item.context["role"] == ["owner"]
    [issue] = memory_tracker().issues
    assert item.github_number == issue.number and item.sync_state == SyncState.SYNCED
    assert issue.title == f"[#{item.pk}] Invoice total is wrong"
    assert set(issue.labels) == {"sev-3", "type/defect", "source/in-app", "module/sales"}
    for text in (
        "/o/x/sales/invoices/new",
        "1.4.2",
        "web-0123456789abcdef",
        "Maple Bakery Inc.",
        str(organisation.public_id),
        "owner",
    ):
        assert text in issue.body
    assert person.email not in issue.body and "Rita" not in issue.body
    assert AuditEvent.platform_events.filter(
        action="support.request.created", object_id=str(item.public_id)
    ).exists()


def test_sin_card_and_bank_numbers_are_redacted() -> None:
    browser, _, organisation = reporter()
    text = (
        f"Employee SIN {SIN} shows on the stub; paid by card {CARD}; "
        "bank 00123-004-7654329 and chequing account 9876543 — compte 12-345-678."
    )

    answer = report(browser, organisation, title=f"SIN {SIN} visible", description=text)

    assert answer.status_code == 201
    item = SupportRequest.objects.get()
    [issue] = memory_tracker().issues
    for stored in (item.title, item.description, issue.title, issue.body):
        for secret in ("046 454 286", "4111 1111 1111 1111", "7654329", "9876543", "12-345-678"):
            assert secret not in stored, (secret, stored)
    assert "[REDACTED]" in item.description and "[REDACTED]" in item.title


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        ("Invoice INV-0042 total 1,234.56", "INV-0042 total 1,234.56"),
        ("Happened on 2026-11-10 at 09:40", "2026-11-10 at 09:40"),
        ("Account 4000 Sales is wrong", "Account 4000 Sales"),  # account codes stay
    ],
)
def test_redaction_keeps_ordinary_numbers(text: str, kept: str) -> None:
    assert kept in scrub_request_text(text)


def test_context_is_scrubbed_too() -> None:
    browser, _, organisation = reporter()
    report(
        browser,
        organisation,
        context={"org": str(organisation.public_id), "route": f"/search?q={SIN.replace(' ', '-')}"},
    )
    assert "046-454-286" not in json.dumps(SupportRequest.objects.get().context)


def test_screenshot_is_stored_in_file_storage(s3: str) -> None:
    browser, _, organisation = reporter()
    shot = png()
    answer = browser.post(
        URL,
        {
            "impact": "cant_work",
            "title": "Pay run button does nothing",
            "context": json.dumps({"org": str(organisation.public_id), "route": "/o/x/payroll"}),
            "screenshot": _upload("screen.png", shot),
        },
    )
    assert answer.status_code == 201, answer.content
    assert answer.json()["severity"] == "sev-2" and answer.json()["has_screenshot"] is True
    item = SupportRequest.objects.get()
    assert item.screenshot_key.startswith(f"support/{item.public_id}/")
    assert open_object(item.screenshot_key).read() == shot
    assert "Screenshot | Yes" in memory_tracker().issues[0].body


def test_screenshot_must_be_an_image(s3: str) -> None:
    browser, _, _ = reporter()
    answer = browser.post(
        URL,
        {"impact": "wrong", "title": "x", "screenshot": _upload("notes.png", b"%PDF-1.4 not")},
    )
    assert answer.status_code == 400
    assert answer.json()["code"] == "support.screenshot.type"
    assert not SupportRequest.objects.exists()


def test_foreign_organisation_is_refused() -> None:
    browser, _, _ = reporter()
    other = client_org(None, "Someone Else Ltd", owner=user("other@example.com"))
    answer = report(browser, other)
    assert answer.status_code == 400 and answer.json()["code"] == "support.request.unknown_org"
    assert not memory_tracker().issues


def test_without_organisation_and_anonymous() -> None:
    browser, _, _ = reporter()
    assert report(browser, None).status_code == 201
    assert SupportRequest.objects.get().context["role"] == []
    assert Client().post(URL, {}, content_type="application/json").status_code in (401, 403)


def test_github_down_keeps_the_request_pending_then_retry_sends_it() -> None:
    browser, _, organisation = reporter()
    memory_tracker().fail = "GitHub answered 503"

    answer = report(browser, organisation)

    assert answer.status_code == 201 and answer.json()["on_github"] is False
    item = SupportRequest.objects.get()
    assert item.sync_state == SyncState.PENDING and item.sync_error == "GitHub answered 503"
    memory_tracker().fail = ""
    assert services.push_pending() == 1
    item.refresh_from_db()
    assert item.sync_state == SyncState.SYNCED and item.github_number == 1
    assert services.push_pending() == 0  # sent once only
    assert len(memory_tracker().issues) == 1


def test_my_requests_lists_only_mine() -> None:
    browser, _, organisation = reporter()
    report(browser, organisation)
    other_browser, _, other_org = reporter("someone@example.com")
    report(other_browser, other_org, title="Theirs")

    mine = browser.get(URL).json()["requests"]

    assert [r["title"] for r in mine] == ["Invoice total is wrong"]
    theirs = SupportRequest.objects.get(title="Theirs")
    assert browser.get(f"{URL}/{theirs.public_id}").status_code == 404
    assert other_browser.get(f"{URL}/{theirs.public_id}").status_code == 200


def _upload(name: str, data: bytes) -> Any:
    from django.core.files.uploadedfile import SimpleUploadedFile

    return SimpleUploadedFile(name, data, content_type="image/png")
