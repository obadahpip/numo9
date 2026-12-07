"""O-03-T06 — the portal upload endpoint of a checklist item: size / type validation, virus-scan
hook, SHA-256 duplicate warning; the portal's list, detail and "not applicable".

Acceptance: a 26 MB file is refused (413); an .exe is refused (415) — also an executable named
.pdf; the same file twice warns (one stored copy). Also: the upload lands in the requesting
organisation's inbox, tagged, scanning, with its scan job queued; a replacement is version 2;
another organisation's URL, a draft or another organisation's request answer 404.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from numo9.files.models import Document
from numo9.jobs.models import JobRun
from numo9.practice import docrequests
from numo9.practice.docrequests import ItemInput
from numo9.tenancy.context import org_context
from tests.files_helpers import EXE, PDF, png
from tests.practice_helpers import EngagementWorld
from tests.request_helpers import draft, items, sent

pytestmark = pytest.mark.django_db


@pytest.fixture
def w(s3: str) -> EngagementWorld:
    return EngagementWorld()


def _browser(person: Any) -> Client:
    browser = Client()
    browser.force_login(person)
    return browser


def _base(w: EngagementWorld, request: Any, org: Any = None) -> str:
    return f"/api/v1/o/{(org or w.maple).public_id}/document-requests/{request.public_id}"


def _upload(browser: Client, url: str, name: str, data: bytes) -> Any:
    return browser.post(url, {"file": SimpleUploadedFile(name, data)})


def _documents(org: Any) -> list[Document]:
    with org_context(org):
        return list(Document.objects.filter(deleted_at__isnull=True).order_by("pk"))


def test_upload_size_type_scan_and_duplicate(w: EngagementWorld) -> None:
    request = sent(w)
    t4, bank, _assets = items(request)
    ana = _browser(w.ana)
    url = f"{_base(w, request)}/items/{t4.public_id}/upload"

    big = _upload(ana, url, "huge.pdf", b"%PDF-1.4\n" + b"0" * (26 * 1024 * 1024))
    assert big.status_code == 413 and big.json()["code"] == "files.too_large"
    exe = _upload(ana, url, "setup.exe", EXE)
    assert exe.status_code == 415 and exe.json()["code"] == "files.type_not_allowed"
    disguised = _upload(ana, url, "invoice.pdf", EXE)
    assert disguised.status_code == 415 and disguised.json()["code"] == "files.type_mismatch"
    assert _documents(w.maple) == []
    t4.refresh_from_db()
    assert t4.status == "pending"

    done = _upload(ana, url, "t4.pdf", PDF)
    assert done.status_code == 201, done.json()
    body = done.json()
    assert body["duplicate"] is False and body["warning"] == ""
    item = body["items"][0]
    assert item["status"] == "uploaded" and item["uploads"][0]["version"] == 1
    assert item["uploads"][0]["document"]["status"] == "scanning"
    assert item["uploads"][0]["uploaded_by"]["name"] == "Ana Owner"
    [stored] = _documents(w.maple)
    assert (stored.period, stored.tax_year, stored.folder) == ("2026-12", 2026, "inbox")
    scans = JobRun.platform_runs.filter(task_name="numo9.files.scan_document")
    assert [r.payload.get("document_id") for r in scans] == [str(stored.public_id)]

    # The same file for another item: warned, linked, not stored twice.
    again = _upload(ana, f"{_base(w, request)}/items/{bank.public_id}/upload", "copy.pdf", PDF)
    assert again.status_code == 201
    assert again.json()["duplicate"] is True
    assert "You already sent this file (t4.pdf)" in again.json()["warning"]
    assert len(_documents(w.maple)) == 1
    assert again.json()["items"][1]["uploads"][0]["duplicate"] is True

    # Replace: version 2, version 1 kept.
    replaced = _upload(ana, url, "t4-photo.png", png())
    uploads = replaced.json()["items"][0]["uploads"]
    assert [(u["version"], u["current"]) for u in uploads] == [(2, True), (1, False)]
    assert replaced.json()["progress"]["uploaded"] == 2


def test_not_applicable_list_and_detail(w: EngagementWorld) -> None:
    w.ana.locale = "fr-CA"
    w.ana.save()
    request = sent(w)
    draft(w, title="Not sent yet")
    t4 = items(request)[0]
    ana = _browser(w.ana)
    url = f"{_base(w, request)}/items/{t4.public_id}/not-applicable"
    missing = ana.post(url, {"reason": " "}, content_type="application/json")
    assert missing.status_code == 400 and missing.json()["code"] == "practice.request.na_reason"
    done = ana.post(url, {"reason": "No employees"}, content_type="application/json")
    assert done.status_code == 200
    assert done.json()["items"][0]["status"] == "na"
    assert done.json()["items"][0]["label"] == "Feuillets T4"  # Ana reads French
    # Accepting is the accountant's: N/A → accepted isn't a move, a second N/A neither.
    twice = ana.post(url, {"reason": "again"}, content_type="application/json")
    assert twice.status_code == 409 and twice.json()["allowed"] == ["pending", "rejected"]
    listing = ana.get(f"/api/v1/o/{w.maple.public_id}/document-requests").json()
    assert [r["title"] for r in listing["requests"]] == ["Year-end 2026"]  # no draft
    assert listing["requests"][0]["progress"]["na"] == 1
    detail = ana.get(_base(w, request)).json()
    assert detail["practice"]["name"] == "Lakeview CPA" and len(detail["items"]) == 3


def test_isolation_other_organisation_and_drafts(w: EngagementWorld) -> None:
    from tests.workspace_helpers import user

    request = sent(w)
    t4 = items(request)[0]
    erable_owner = user("eve@erable.ca", "Eve Erable")
    from numo9.tenancy.models import OrganisationMember, OrganisationRole

    OrganisationMember.objects.create(
        organisation=w.erable, user=erable_owner, role=OrganisationRole.OWNER
    )
    theirs = docrequests.create_request(w.firm, w.erable, items=[ItemInput("Bank")])
    docrequests.send(theirs)
    their_item = items(theirs)[0]
    ana, eve = _browser(w.ana), _browser(erable_owner)
    # Ana can't reach Érable's organisation at all…
    path = f"{_base(w, theirs, w.erable)}/items/{their_item.public_id}/upload"
    assert _upload(ana, path, "x.pdf", PDF).status_code == 404
    # …nor Érable's request through her own organisation's URL.
    crossed = f"{_base(w, theirs)}/items/{their_item.public_id}/upload"
    assert _upload(ana, crossed, "x.pdf", PDF).status_code == 404
    # Eve can't upload to Maple & Pine's request through Érable's URL.
    sneaky = f"{_base(w, request, w.erable)}/items/{t4.public_id}/upload"
    assert _upload(eve, sneaky, "x.pdf", PDF).status_code == 404
    assert ana.get(_base(w, theirs)).status_code == 404
    hidden = draft(w)
    assert ana.get(_base(w, hidden)).status_code == 404
    assert _documents(w.maple) == [] and _documents(w.erable) == []
