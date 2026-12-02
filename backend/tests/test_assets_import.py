"""I-01-T20 — fixed-asset import (CSV / XLSX): column mapping suggested from the headers, dry run
with errors per row (nothing written), opening accumulated amortization, and a re-import that
creates 0 duplicates (matched by asset number)."""

from __future__ import annotations

import io
from decimal import Decimal
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from numo9.assets.importing import import_assets
from numo9.assets.models import AssetStatus, FixedAsset
from numo9.imports.parser import parse_file
from numo9.tenancy.context import org_context

from .asset_helpers import asset_books

pytestmark = pytest.mark.django_db

CSV = (
    "Asset number,Name,Asset type,Purchase date,Cost,Accumulated depreciation,CCA class,"
    "Book method,Useful life (months),Serial\n"
    'FA-0101,Reception desk,Furniture and fixtures,2024-03-01,"$8,000.00",1600.00,8,'
    "straight-line,120,RD-1\n"
    "FA-0102,Dell laptop,Computer equipment,2026-02-10,1899.00,,50,,,SN-77\n"
    "FA-0103,Forklift,No such type,2026-01-05,18000,,8,,,\n"
    "FA-0104,Van,Vehicles,2026-13-40,42000,,10,,,\n"
    "FA-0101,Duplicate row,Furniture and fixtures,2024-03-01,10,,8,,,\n"
)


@pytest.fixture
def ctx() -> dict[str, Any]:
    books: dict[str, Any] = asset_books()
    client = APIClient()
    client.force_authenticate(books["owner"])
    books.update(api=client, url=f"/api/v1/o/{books['org'].public_id}/assets/import")
    return books


def upload(ctx: dict[str, Any], data: bytes, name: str = "register.csv", **form: str) -> Any:
    return ctx["api"].post(
        ctx["url"], {"file": SimpleUploadedFile(name, data), **form}, format="multipart"
    )


def assets(ctx: dict[str, Any]) -> list[FixedAsset]:
    with org_context(ctx["org"]):
        return list(FixedAsset.objects.filter(deleted_at__isnull=True).order_by("number"))


def test_dry_run_reports_errors_per_row_and_writes_nothing(ctx: dict[str, Any]) -> None:
    answer = upload(ctx, CSV.encode())
    assert answer.status_code == 200, answer.data
    body = answer.data
    assert body["applied"] is False
    assert body["columns"]["Accumulated depreciation"] == "opening_accum_dep"
    assert body["columns"]["Asset type"] == "asset_type"
    assert body["counts"] == {"create": 2, "update": 0, "unchanged": 0, "error": 3}
    rows = {r["row"]: r for r in body["rows"]}
    assert rows[2]["action"] == "create"
    assert rows[2]["changes"]["opening_accum_dep"] == [None, "1600.00"]
    assert rows[4]["errors"][0]["code"] == "assets.import.asset_type"
    assert rows[5]["errors"][0]["field"] == "purchase_date"
    assert rows[6]["errors"][0]["code"] == "assets.import.duplicate_row"
    assert assets(ctx) == []


def test_apply_then_reimport_creates_no_duplicates(ctx: dict[str, Any]) -> None:
    good = "\n".join(CSV.splitlines()[:3]) + "\n"
    applied = upload(ctx, good.encode(), apply="true").data
    assert applied["applied"] is True and applied["counts"]["create"] == 2
    desk, laptop = assets(ctx)
    assert (desk.number, desk.cost, desk.opening_accum_dep) == (
        "FA-0101",
        Decimal("8000.00"),
        Decimal("1600.00"),
    )
    assert desk.status == AssetStatus.REGISTERED and desk.cca_class is not None
    assert desk.useful_life_months == 120 and desk.serial_number == "RD-1"
    # Type defaults for what the row doesn't say: computers are 36 months straight-line.
    assert (laptop.book_method, laptop.useful_life_months) == ("sl", 36)
    assert laptop.in_service_date == laptop.purchase_date
    again = upload(ctx, good.encode(), apply="true").data
    assert again["counts"] == {"create": 0, "update": 0, "unchanged": 2, "error": 0}
    assert len(assets(ctx)) == 2
    changed = good.replace("SN-77", "SN-78")
    update = upload(ctx, changed.encode(), apply="true").data
    assert update["counts"]["update"] == 1
    [row] = [r for r in update["rows"] if r["action"] == "update"]
    assert row["changes"] == {"serial_number": ["SN-77", "SN-78"]}
    assert len(assets(ctx)) == 2


def test_xlsx_and_registration_rules(ctx: dict[str, Any]) -> None:
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.append(["Asset number", "Name", "Asset type", "Cost", "Status", "CCA class"])
    sheet.append(["FA-0201", "Shelving", "Furniture and fixtures", 2500, "registered", ""])
    sheet.append(["FA-0202", "Chairs", "Furniture and fixtures", 900, "draft", "8"])
    out = io.BytesIO()
    book.save(out)
    body = upload(ctx, out.getvalue(), "register.xlsx", apply="true").data
    rows = {r["key"]: r for r in body["rows"]}
    # Registered needs an in-service date (none given): a named error, nothing saved for it.
    assert rows["FA-0201"]["action"] == "error"
    assert {e["field"] for e in rows["FA-0201"]["errors"]} >= {"in_service_date"}
    assert rows["FA-0202"]["action"] == "create"
    [chairs] = assets(ctx)
    assert chairs.status == AssetStatus.DRAFT


def test_runner_is_registered_with_the_import_framework(ctx: dict[str, Any]) -> None:
    from numo9.imports.fields import get_entity
    from numo9.imports.runs import runner

    assert get_entity("assets.fixed_asset").field("number").match_key
    assert runner("assets.fixed_asset") is import_assets
    sheet = parse_file(b"Asset number,Name\nFA-1,Desk\n", "x.csv").sheet
    with org_context(ctx["org"]):
        report = import_assets(sheet, {"Asset number": "number", "Name": "name"})
    assert report.rows[0].errors[0].code == "assets.import.required"
