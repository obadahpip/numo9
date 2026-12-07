"""T-01-T08 — upload API ``POST /api/v1/o/<org>/imports/xero/batches/<id>/files``: stored with
A-06 (organisation prefix), MIME by content, ClamAV scan, SHA-256 dedupe within the batch; 25 MB
by default and up to 100 MB when configured; permission data.import; another organisation's
batch is 404."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from numo9.accounts.models import User
from numo9.files import storage
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from numo9.xero_import import uploads
from numo9.xero_import.models import ImportFile
from tests.files_helpers import EICAR
from tests.journal_helpers import people
from tests.xero_import_helpers import fixture_bytes

pytestmark = pytest.mark.django_db
MB = 1024 * 1024


@pytest.fixture
def ctx(s3: str, clamd: Any) -> dict[str, Any]:
    org = Organisation.objects.create(name="Northbay Trail Outfitters")
    found = people(org)
    owner, adviser = Client(), Client()
    owner.force_login(found["owner"])
    adviser.force_login(found["adviser"])
    base = f"/api/v1/o/{org.public_id}/imports/xero/batches"
    made = owner.post(base, {"conversion_date": "2026-07-01"}, content_type="application/json")
    assert made.status_code == 201, made.content
    return {"org": org, "owner": owner, "adviser": adviser, "base": base, "batch": made.json()}


def upload(client: Client, ctx: dict[str, Any], name: str, data: bytes) -> Any:
    url = f"{ctx['base']}/{ctx['batch']['id']}/files"
    return client.post(url, {"file": SimpleUploadedFile(name, data)})


def test_upload_stored_with_a06_and_listed(ctx: dict[str, Any]) -> None:
    data = fixture_bytes("contacts", "sample_contacts.csv")
    answer = upload(ctx["adviser"], ctx, "sample_contacts.csv", data)
    assert answer.status_code == 201, answer.content
    body = answer.json()["files"][0]
    assert (body["name"], body["mime"], body["size"]) == (
        "sample_contacts.csv",
        "text/csv",
        len(data),
    )
    with org_context(ctx["org"]):
        file = ImportFile.objects.get(public_id=body["id"])
        assert storage.key_in_org(ctx["org"], file.file_key)
    assert storage.open_object(file.file_key).read() == data
    detail = ctx["owner"].get(f"{ctx['base']}/{ctx['batch']['id']}").json()
    assert [f["name"] for f in detail["files"]] == ["sample_contacts.csv"]
    xlsx = upload(
        ctx["owner"], ctx, "tb.xlsx", fixture_bytes("trial_balance", "refined_trial_balance.xlsx")
    )
    assert xlsx.status_code == 201 and xlsx.json()["files"][0]["mime"].endswith("sheet")


def test_same_file_twice_is_already_uploaded(ctx: dict[str, Any]) -> None:
    data = fixture_bytes("chart_of_accounts", "refined_chart_of_accounts.csv")
    assert upload(ctx["owner"], ctx, "coa.csv", data).status_code == 201
    again = upload(ctx["owner"], ctx, "coa (1).csv", data)
    assert again.status_code == 409
    assert again.json()["code"] == "xero_import.file.duplicate"
    assert "already uploaded" in again.json()["detail"] and "coa.csv" in again.json()["detail"]
    with org_context(ctx["org"]):
        assert ImportFile.objects.count() == 1


def test_virus_type_and_size_refused(ctx: dict[str, Any], settings: Any) -> None:
    infected = upload(ctx["owner"], ctx, "eicar.csv", b"Code,Name\r\n" + EICAR + b"\r\n")
    assert infected.status_code == 422 and infected.json()["code"] == "xero_import.file.infected"
    renamed = upload(ctx["owner"], ctx, "coa.xlsx", b"*Code,*Name\r\n1000,Petty Cash\r\n")
    assert renamed.status_code == 415 and renamed.json()["code"] == "files.type_mismatch"
    pdf = upload(ctx["owner"], ctx, "report.pdf", b"%PDF-1.4")
    assert pdf.status_code == 415 and pdf.json()["code"] == "xero_import.file.type"
    with org_context(ctx["org"]):
        assert ImportFile.objects.count() == 0
    assert uploads.max_file_size() == 25 * MB
    big = b"*Code,*Name\r\n" + b"1000,Petty Cash\r\n" * (26 * MB // 17)
    too_large = upload(ctx["owner"], ctx, "big.csv", big)
    assert too_large.status_code == 413 and too_large.json()["code"] == "xero_import.file.too_large"
    settings.NUMO9_IMPORT_MAX_FILE_SIZE = 100 * MB
    assert uploads.max_file_size() == 100 * MB
    assert upload(ctx["owner"], ctx, "big.csv", big).status_code == 201
    settings.NUMO9_IMPORT_MAX_FILE_SIZE = 500 * MB
    assert uploads.max_file_size() == 100 * MB  # never above the ceiling


def test_scanner_down_permission_and_other_organisation(ctx: dict[str, Any], clamd: Any) -> None:
    clamd.close()
    down = upload(ctx["owner"], ctx, "c.csv", fixture_bytes("items", "sample_items.csv"))
    assert down.status_code == 503 and down.json()["code"] == "xero_import.file.scan_unavailable"
    employee = User.objects.create_user("emp@northbay.example", name="Emp")
    OrganisationMember.objects.create(organisation=ctx["org"], user=employee, role="employee")
    client = Client()
    client.force_login(employee)
    assert client.get(ctx["base"]).status_code == 403
    assert upload(client, ctx, "c.csv", b"a,b\r\n1,2\r\n").status_code == 403
    other = Organisation.objects.create(name="Elsewhere Ltd")
    other_base = f"/api/v1/o/{other.public_id}/imports/xero/batches"
    assert ctx["owner"].get(other_base).status_code == 404
    again = ctx["owner"].post(
        ctx["base"], {"conversion_date": "2026-07-01"}, content_type="application/json"
    )
    assert again.status_code == 400 and again.json()["code"] == "xero_import.batch.exists"


def test_tenant_sweep(s3: str, clamd: Any) -> None:
    from numo9.tenancy.sweep import run_sweep

    results = run_sweep(urlconf="tests.xero_import_sweep_urls")
    # + import, tieout, drill, exceptions, fix, undo, finalise, audit + export (T-01-T44 … T50)
    # and the practice's migrations board (T-01-T52: exempt like every /api/v1/practice/ route)
    assert len(results) == 21
    assert [r.route for r in results if r.kind == "exempt"] == [
        "api/v1/practice/imports/xero/board"
    ]
    assert [r.problems for r in results if not r.ok] == []
