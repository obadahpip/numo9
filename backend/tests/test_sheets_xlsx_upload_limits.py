"""L-04-T06 — file size / type limits via A-06 (25 MB) and the virus-scan hook.

Acceptance: an oversize file is refused with A-06's message (413 files.too_large). Also: empty,
not .xlsx, a renamed text file (A-06 content detection), an infected file (the hook's signature
named) and an unreachable scanner (503, never imported unscanned) are refused, and no sheet is
created; a clean workbook imports.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from numo9.files import clamav, services
from numo9.sheets import uploads
from numo9.sheets.models import Workbook
from numo9.tenancy.models import Organisation
from tests.journal_helpers import people
from tests.sheet_xlsx_helpers import working_paper

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple Bakery Inc.")
    who = people(org)
    client = Client()
    client.force_login(who["owner"])
    scanned: list[int] = []

    def scan(data: bytes) -> clamav.ScanResult:
        scanned.append(len(data))
        return clamav.ScanResult(clean=True)

    monkeypatch.setattr(uploads, "SCAN_HOOKS", [scan])
    return {"org": org, "client": client, "scanned": scanned}


def upload(ctx: dict[str, Any], name: str, data: bytes) -> Any:
    return ctx["client"].post(
        f"/api/v1/o/{ctx['org'].public_id}/sheets/import",
        {"file": SimpleUploadedFile(name, data)},
    )


def sheets(ctx: dict[str, Any]) -> int:
    return Workbook._base_manager.filter(organisation=ctx["org"]).count()


def test_an_oversize_file_is_refused_with_a_message(
    ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    data = working_paper()
    monkeypatch.setattr(services, "MAX_FILE_SIZE", len(data) - 1)  # 25 MB in production
    response = upload(ctx, "Lead.xlsx", data)
    assert response.status_code == 413
    body = response.json()
    assert body["code"] == "files.too_large"
    assert "files are limited to 25 MB. Split or compress it and try again." in body["detail"]
    assert sheets(ctx) == 0 and ctx["scanned"] == []


def test_wrong_types_are_refused(ctx: dict[str, Any]) -> None:
    empty = upload(ctx, "Lead.xlsx", b"")
    assert empty.status_code == 400  # files.empty
    pdf = upload(ctx, "Lead.pdf", b"%PDF-1.7 not a workbook")
    assert pdf.status_code == 415 and pdf.json()["code"] == "sheets.import.not_xlsx"
    exe = upload(ctx, "Lead.exe", b"MZ")
    assert exe.status_code == 415 and exe.json()["code"] == "files.type_not_allowed"
    renamed = upload(ctx, "Lead.xlsx", b"Account,Balance\nCash,1234.50\n")
    assert renamed.status_code == 415 and renamed.json()["code"] == "files.type_mismatch"
    assert sheets(ctx) == 0 and ctx["scanned"] == []


def test_the_virus_scan_hook(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        uploads,
        "SCAN_HOOKS",
        [lambda data: clamav.ScanResult(clean=False, signature="Win.Test.EICAR_HDB-1")],
    )
    infected = upload(ctx, "Lead.xlsx", working_paper())
    assert infected.status_code == 422
    assert infected.json() == {
        "code": "sheets.import.infected",
        "detail": "Lead.xlsx contains a virus (Win.Test.EICAR_HDB-1) and wasn't imported.",
    }

    def down(data: bytes) -> clamav.ScanResult:
        raise clamav.ScannerUnavailable("clamd unreachable")

    monkeypatch.setattr(uploads, "SCAN_HOOKS", [down])
    unavailable = upload(ctx, "Lead.xlsx", working_paper())
    assert unavailable.status_code == 503
    assert unavailable.json()["code"] == "sheets.import.scan_unavailable"
    assert sheets(ctx) == 0


def test_a_clean_workbook_is_scanned_and_imported(ctx: dict[str, Any]) -> None:
    data = working_paper()
    response = upload(ctx, "Lead.xlsx", data)
    assert response.status_code == 201, response.content
    assert ctx["scanned"] == [len(data)] and sheets(ctx) == 1


def test_the_default_hook_is_a6s_clamav(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[list[bytes]] = []

    def scan(chunks: Any) -> clamav.ScanResult:
        seen.append(list(chunks))
        return clamav.ScanResult(True)

    monkeypatch.setattr(clamav, "scan", scan)
    assert uploads.SCAN_HOOKS[0](b"PK..") == clamav.ScanResult(True)
    assert seen == [[b"PK.."]]
