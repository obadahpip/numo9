"""Y-02-T33 — "Receipt ready to review": the app that uploaded a receipt is told when its reading
ends.

Checked end to end: a PDF sent from the app through a resumable upload session, scanned clean and
read by the E-05 reader → one notification for the uploader with the link to the capture item
(``/o/<org>/purchases/capture/<item>``, which the app opens as ``/captures/<item>``), in the app and
queued as a push to their phone, amount-free, in their language; a failed reading says so; the web
upload (no session) and a redelivered task notify nobody; a confirmed item is never announced.
"""

from __future__ import annotations

import hashlib
from typing import Any

import pytest
import requests
from django.test import Client

from numo9.capture import providers
from numo9.capture.models import ExtractionJob, ReviewStatus
from numo9.capture.notify import notify_reading_finished
from numo9.capture.providers.base import PasswordProtected
from numo9.capture.providers.fixture import FixtureProvider
from numo9.capture.tasks import read_document
from numo9.files.models import Document
from numo9.files.tasks import scan_document
from numo9.files.upload_sessions import PART_SIZE
from numo9.mobile.models import MobileDevice, PushMessage
from numo9.notifications.models import Notification
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.capture_helpers import result_of
from tests.files_helpers import PDF, FakeClamd, api, owner_of, upload
from tests.job_helpers import deliver
from tests.mobile_helpers import IPHONE

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]

URL = "/api/v1/documents/upload-sessions"


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple Leaf Supply Ltd.")


@pytest.fixture
def owner(org: Organisation) -> Any:
    person = owner_of(org)
    MobileDevice.objects.create(
        user=person,
        device_id=IPHONE["device_id"],
        platform="ios",
        app_version="1.0.0",
        push_token=IPHONE["push_token"],
    )
    return person


@pytest.fixture
def fixture_provider(settings: Any) -> Any:
    settings.NUMO9_CAPTURE_PROVIDER = "fixture"
    provider = providers.get("fixture")
    assert isinstance(provider, FixtureProvider)
    provider.reset()
    yield provider
    provider.reset()


def upload_from_app(org: Organisation, owner: Any, data: bytes, sent: list[dict[str, Any]]) -> str:
    """The app's flow: session → PUT the part → complete → clean scan. Returns the document id."""
    client = Client(HTTP_X_NUMO9_ORG=str(org.public_id))
    client.force_login(owner)
    started = client.post(
        URL,
        {
            "filename": "Receipt 2026-12-16.pdf",
            "content_type": "application/pdf",
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "idempotency_key": "job-1",
        },
        content_type="application/json",
    ).json()
    assert len(data) <= PART_SIZE
    answer = requests.put(started["parts"][0]["url"], data=data, timeout=30)
    assert answer.status_code == 200
    done = client.post(f"{URL}/{started['id']}/complete").json()
    scan = next(m for m in sent if m["task"] == "numo9.files.scan_document")
    assert deliver(scan_document, scan) == {"status": "clean"}
    return str(done["document"]["id"])


def read(sent: list[dict[str, Any]]) -> Any:
    (message,) = [m for m in sent if m["task"] == "numo9.capture.read_document"]
    return deliver(read_document, message)


def test_reading_done_notifies_the_uploader_with_the_capture_link(
    org: Organisation,
    owner: Any,
    sent: list[dict[str, Any]],
    clamd: FakeClamd,
    fixture_provider: Any,
) -> None:
    fixture_provider.prepare(PDF, result_of("Staples", "Invoice # 4821", "TOTAL $56.50"))
    document_id = upload_from_app(org, owner, PDF, sent)
    assert read(sent)["status"] == "done"

    with org_context(org):
        job = ExtractionJob.objects.get(document__public_id=document_id)
        (note,) = Notification.objects.filter(recipient=owner)
    assert note.title_key == "notifications.capture.ready"
    assert note.link == f"/o/{org.public_id}/purchases/capture/{job.public_id}"
    assert note.body_params == {"name": "Receipt 2026-12-16.pdf"}
    (message,) = PushMessage.objects.filter(device__user=owner)
    assert message.kind == "capture.item.ready"
    assert message.payload["title"] == "Receipt ready to review"
    assert message.payload["link"] == note.link
    assert "56.50" not in str(message.payload)  # amount-free on the lock screen

    # a redelivered task reads nothing again and notifies nobody again
    read(sent)
    with org_context(org):
        assert Notification.objects.filter(recipient=owner).count() == 1


def test_a_failed_reading_says_so_in_french_for_a_french_speaker(
    org: Organisation,
    owner: Any,
    sent: list[dict[str, Any]],
    clamd: FakeClamd,
    fixture_provider: Any,
) -> None:
    owner.locale = "fr-ca"
    owner.save(update_fields=["locale"])
    fixture_provider.fail(PDF, PasswordProtected())
    upload_from_app(org, owner, PDF, sent)
    assert read(sent)["status"] == "failed"
    with org_context(org):
        (note,) = Notification.objects.filter(recipient=owner)
    assert note.title_key == "notifications.capture.read_failed"
    (message,) = PushMessage.objects.filter(device__user=owner)
    assert message.payload["title"] == "Le reçu n’a pas pu être lu"


def test_a_web_upload_is_not_pushed(
    org: Organisation,
    owner: Any,
    sent: list[dict[str, Any]],
    clamd: FakeClamd,
    fixture_provider: Any,
) -> None:
    fixture_provider.prepare(PDF, result_of("Staples", "TOTAL $56.50"))
    response = upload(api(owner), org, "staples.pdf", PDF)
    assert response.status_code == 200
    scan = next(m for m in sent if m["task"] == "numo9.files.scan_document")
    deliver(scan_document, scan)
    assert read(sent)["status"] == "done"
    with org_context(org):
        assert not Notification.objects.filter(recipient=owner).exists()
    assert not PushMessage.objects.exists()


def test_a_handled_item_is_never_announced(
    org: Organisation,
    owner: Any,
    sent: list[dict[str, Any]],
    clamd: FakeClamd,
    fixture_provider: Any,
) -> None:
    fixture_provider.prepare(PDF, result_of("Staples", "TOTAL $56.50"))
    document_id = upload_from_app(org, owner, PDF, sent)
    read(sent)
    with org_context(org):
        Notification.objects.all().delete()
        job = ExtractionJob.objects.get(document__public_id=document_id)
        job.review_status = ReviewStatus.DISMISSED
        job.save(update_fields=["review_status"])
        assert notify_reading_finished(job) is False
        assert not Notification.objects.exists()
        assert Document.objects.filter(public_id=document_id).exists()
