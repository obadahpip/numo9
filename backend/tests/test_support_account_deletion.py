"""Y-02-T44 / Y-04-T08 — account deletion request (App Store 5.1.1(v), Google Play).

Acceptance: "Account deletion request creates ticket + email". ``POST
/api/v1/support/account-deletion`` (the app's Settings › Delete my account, and the web page linked
from the Play listing) creates a support ticket of kind ``account_deletion`` (audited, sent to
GitHub without the person's name or email) and emails the person a confirmation in their
language with the request number. Asking again while it is open returns the same request and
sends no second email; ``GET`` answers the open request (``404`` without one). Works with the
app's bearer token and with the web session; anonymous callers are refused.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.core import mail
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.support.models import Kind, Status, SupportRequest
from numo9.support.tracker import memory_tracker
from tests.auth_helpers import make_user
from tests.mobile_helpers import signed_in_app
from tests.support_helpers import reporter, reset_tracker

pytestmark = pytest.mark.django_db

URL = "/api/v1/support/account-deletion"


@pytest.fixture(autouse=True)
def _tracker() -> Any:
    reset_tracker()
    yield
    reset_tracker()


def test_request_creates_ticket_and_confirmation_email(
    django_capture_on_commit_callbacks: Any,
) -> None:
    browser, person, organisation = reporter()
    with django_capture_on_commit_callbacks(execute=True):
        answer = browser.post(
            URL,
            {
                "reason": "I sold the business. SIN 046 454 286",
                "context": {"org": str(organisation.public_id), "app_version": "1.0.0"},
            },
            content_type="application/json",
        )
    assert answer.status_code == 201, answer.content
    body = answer.json()
    item = SupportRequest.objects.get(public_id=body["id"])
    assert body["number"] == item.pk and body["status"] == "received"
    assert body["email"] == person.email
    assert item.kind == Kind.ACCOUNT_DELETION and item.reporter == person
    assert item.organisation == organisation and item.context["app_version"] == "1.0.0"
    assert "046 454 286" not in item.description  # scrubbed like every ticket
    # The ticket reaches support (GitHub) without the person's name or email.
    [issue] = memory_tracker().issues
    assert "account-deletion" in issue.labels
    assert person.email not in issue.body and "Rita" not in issue.body
    # The confirmation email, with the request number.
    [email] = mail.outbox
    assert email.to == [person.email]
    assert f"#{item.pk}" in email.subject
    assert "within 30 days" in email.body and person.email in email.body
    assert (
        AuditEvent.platform_events.filter(action="support.account_deletion.requested").count() == 1
    )


def test_asking_again_returns_the_open_request_without_a_second_email(
    django_capture_on_commit_callbacks: Any,
) -> None:
    browser, _person, _organisation = reporter()
    with django_capture_on_commit_callbacks(execute=True):
        first = browser.post(URL, {}, content_type="application/json")
        again = browser.post(URL, {"reason": "twice"}, content_type="application/json")
    assert first.status_code == 201 and again.status_code == 200
    assert again.json()["id"] == first.json()["id"]
    assert SupportRequest.objects.filter(kind=Kind.ACCOUNT_DELETION).count() == 1
    assert len(mail.outbox) == 1
    shown = browser.get(URL)
    assert shown.status_code == 200 and shown.json()["number"] == first.json()["number"]
    # Once support closes it, a new request can be made.
    SupportRequest.objects.update(status=Status.CLOSED)
    assert browser.get(URL).status_code == 404
    with django_capture_on_commit_callbacks(execute=True):
        assert browser.post(URL, {}, content_type="application/json").status_code == 201
    assert len(mail.outbox) == 2


def test_no_open_request_is_404_with_its_code() -> None:
    browser, _person, _organisation = reporter()
    answer = browser.get(URL)
    assert answer.status_code == 404
    assert answer.json()["code"] == "support.account_deletion.none"


def test_the_app_requests_with_its_bearer_token_and_the_email_is_in_french(
    django_capture_on_commit_callbacks: Any,
) -> None:
    person = make_user()
    person.locale = "fr-ca"
    person.save(update_fields=["locale"])
    app, _device = signed_in_app()
    with django_capture_on_commit_callbacks(execute=True):
        answer = app.post(URL, {"context": {"app_version": "1.0.0", "locale": "fr-CA"}})
    assert answer.status_code == 201, answer.content
    [email] = mail.outbox
    assert email.to == [person.email]
    assert "suppression de votre compte Numo9" in email.subject
    assert "dans un délai de 30 jours" in email.body


def test_anonymous_is_refused() -> None:
    assert Client().post(URL, {}, content_type="application/json").status_code in (401, 403)
    assert not SupportRequest.objects.exists()


def test_another_persons_request_is_not_shown() -> None:
    browser, _person, _organisation = reporter()
    assert browser.post(URL, {}, content_type="application/json").status_code == 201
    other = Client()
    other.force_login(make_user("lee@birch.ca", name="Lee Chan"))
    assert other.get(URL).status_code == 404
