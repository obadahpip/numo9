"""Y-02-T32 — resumable upload sessions ``/api/v1/documents/upload-sessions`` (S3 multipart with
presigned part URLs, on the local S3 API the file tests use).

Acceptance: a 20 MB PDF uploads in parts with a resume (the connection drops after two parts, the
session tells which parts are done and gives fresh URLs for the rest), completing creates the
document in the inbox, queues the virus scan, and a clean scan starts the E-05 reading; > 25 MB is
refused. Also: completing is idempotent; the same idempotency key returns the same session and
never a second upload (another file under it → 409); incomplete → 409 naming the missing parts; a
checksum that doesn't match → 422 and the file is removed; another person's session, another
organisation and no organisation → 404.
"""

from __future__ import annotations

import hashlib
from typing import Any

import pytest
import requests
from django.test import Client

from numo9.files.models import Document, DocumentStatus
from numo9.files.tasks import scan_document
from numo9.files.upload_session_models import UploadSession
from numo9.files.upload_sessions import PART_SIZE
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.files_helpers import PDF, FakeClamd, owner_of
from tests.job_helpers import deliver

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]

URL = "/api/v1/documents/upload-sessions"
MB = 1024 * 1024


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple Leaf Supply Ltd.")


@pytest.fixture
def owner(org: Organisation) -> Any:
    return owner_of(org)


def client_for(user: Any, org: Organisation) -> Client:
    client = Client(HTTP_X_NUMO9_ORG=str(org.public_id))
    client.force_login(user)
    return client


def pdf_of(size: int) -> bytes:
    return PDF + b"0" * (size - len(PDF))


def start(client: Client, data: bytes, key: str = "job-1", name: str = "receipt.pdf") -> Any:
    return client.post(
        URL,
        {
            "filename": name,
            "content_type": "application/pdf",
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "idempotency_key": key,
        },
        content_type="application/json",
    )


def put_part(session: dict[str, Any], number: int, data: bytes) -> None:
    part = session["parts"][number - 1]
    chunk = data[(number - 1) * PART_SIZE : number * PART_SIZE]
    answer = requests.put(part["url"], data=chunk, timeout=30)
    assert answer.status_code == 200, answer.text


def test_a_20_mb_pdf_uploads_in_parts_with_a_resume(
    org: Organisation, owner: Any, sent: list[dict[str, Any]], clamd: FakeClamd
) -> None:
    client = client_for(owner, org)
    data = pdf_of(20 * MB)
    started = start(client, data)
    assert started.status_code == 201, started.json()
    session = started.json()
    assert session["status"] == "open" and session["part_count"] == 4
    assert [p["size"] for p in session["parts"]] == [PART_SIZE] * 4
    assert all(p["url"] and not p["done"] for p in session["parts"])
    put_part(session, 1, data)
    put_part(session, 2, data)
    # the connection drops; the app asks where it was
    resumed = client.get(f"{URL}/{session['id']}").json()
    assert [p["done"] for p in resumed["parts"]] == [True, True, False, False]
    assert [p["url"] is None for p in resumed["parts"]] == [True, True, False, False]
    assert resumed["parts_done"] == 2
    early = client.post(f"{URL}/{session['id']}/complete")
    assert early.status_code == 409
    assert early.json()["code"] == "files.upload_session.incomplete"
    assert early.json()["missing_parts"] == [3, 4]
    put_part(resumed, 3, data)
    put_part(resumed, 4, data)
    done = client.post(f"{URL}/{session['id']}/complete")
    assert done.status_code == 200, done.json()
    body = done.json()
    assert body["status"] == "completed" and body["parts_done"] == 4
    assert body["document"]["status"] == "scanning" and body["document"]["duplicate"] is False
    with org_context(org):
        document = Document.objects.get(public_id=body["document"]["id"])
    assert document.size == 20 * MB and document.folder == "inbox"
    assert document.sha256 == hashlib.sha256(data).hexdigest()
    # the virus scan is queued; a clean scan starts the E-05 reading of the PDF
    scan = [m for m in sent if m["task"] == "numo9.files.scan_document"]
    assert len(scan) == 1
    assert deliver(scan_document, scan[0]) == {"status": "clean"}
    assert [m["task"] for m in sent].count("numo9.capture.read_document") == 1
    # completing again answers the same result (a retried request)
    again = client.post(f"{URL}/{session['id']}/complete")
    assert again.status_code == 200 and again.json()["document"]["id"] == body["document"]["id"]
    assert len([m for m in sent if m["task"] == "numo9.files.scan_document"]) == 1


def test_more_than_25_mb_is_refused(org: Organisation, owner: Any) -> None:
    client = client_for(owner, org)
    answer = client.post(
        URL,
        {
            "filename": "scan.pdf",
            "size": 26 * MB,
            "sha256": "a" * 64,
            "idempotency_key": "big",
        },
        content_type="application/json",
    )
    assert answer.status_code == 413 and answer.json()["code"] == "files.too_large"
    with org_context(org):
        assert not UploadSession.objects.exists() and not Document.objects.exists()


def test_the_same_key_returns_the_same_session(org: Organisation, owner: Any) -> None:
    client = client_for(owner, org)
    data = pdf_of(1 * MB)
    first = start(client, data, key="job-7")
    second = start(client, data, key="job-7")
    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json()["id"] == second.json()["id"]
    with org_context(org):
        assert UploadSession.objects.count() == 1 and Document.objects.count() == 1
    other = start(client, pdf_of(2 * MB), key="job-7")
    assert other.status_code == 409 and other.json()["code"] == "files.upload_session.key_reused"


def test_a_damaged_file_is_removed(org: Organisation, owner: Any) -> None:
    client = client_for(owner, org)
    data = pdf_of(1 * MB)
    session = start(client, data).json()
    corrupted = data[:-1] + b"1"
    put_part(session, 1, corrupted)
    answer = client.post(f"{URL}/{session['id']}/complete")
    assert answer.status_code == 422
    assert answer.json()["code"] == "files.upload_session.checksum_mismatch"
    state = client.get(f"{URL}/{session['id']}").json()
    assert state["status"] == "failed"
    assert state["error_code"] == "files.upload_session.checksum_mismatch"
    with org_context(org):
        row = UploadSession.objects.select_related("document").get(public_id=session["id"])
        assert row.document.deleted_at is not None
    retried = client.post(f"{URL}/{session['id']}/complete")
    assert retried.status_code == 409 and retried.json()["code"] == "files.upload_session.failed"


@pytest.mark.tenant_isolation
def test_only_your_own_sessions_in_the_active_organisation(org: Organisation, owner: Any) -> None:
    session = start(client_for(owner, org), pdf_of(MB)).json()
    colleague = owner_of(org, "sam@maple.ca")
    theirs = client_for(colleague, org)
    assert theirs.get(f"{URL}/{session['id']}").status_code == 404
    assert theirs.post(f"{URL}/{session['id']}/complete").status_code == 404
    other = Organisation.objects.create(name="Elsewhere Ltd.")
    OrganisationMember.objects.create(organisation=other, user=owner, role="owner")
    elsewhere = client_for(owner, other)
    assert elsewhere.get(f"{URL}/{session['id']}").status_code == 404
    stranger = Organisation.objects.create(name="Not mine Ltd.")
    assert client_for(owner, stranger).get(f"{URL}/{session['id']}").status_code == 404
    bare = Client()
    bare.force_login(owner)
    assert bare.get(f"{URL}/{session['id']}").status_code == 404
    with org_context(org):
        row = UploadSession.objects.select_related("document").get(public_id=session["id"])
    assert row.document.file_key.startswith(f"org/{org.public_id}/")
    assert row.document.status == DocumentStatus.UPLOADING
