"""H-01-T21 — item import and export: a CSV creates items (suggested mapping, codes, SKU,
category by name, accounts by code); the dry run writes nothing and reports exactly what the
import does; re-importing the export gives 0 duplicates and 0 changes; a blank cell leaves a
field alone and __CLEAR__ empties it; rows match by code then SKU, never by name; bad cells are
reported per row; XLSX export reads back."""

from __future__ import annotations

import io
from decimal import Decimal
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from openpyxl import load_workbook

from numo9.items.models import Item
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.item_helpers import category
from tests.journal_helpers import people
from tests.ledger_helpers import account

pytestmark = pytest.mark.django_db

CSV = (
    "Code,Name,Type,SKU,Barcode,Category,Sale price,Cost,Sales account\n"
    "CH-100,Oak dining chair,service,CH-OAK,0012345678905,Chairs,150,93,4000\n"
    "SV-1,Design consultation,service,,,,120,,4000\n"
)


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    client = Client()
    client.force_login(people(org)["owner"])
    with org_context(org):
        category(org, "Chairs")
        sales = account(org, "4000", "Sales", "revenue")
    base = f"/api/v1/o/{org.public_id}/inventory/items"
    return {"org": org, "client": client, "base": base, "sales": sales}


def upload(ctx: dict[str, Any], text: str | bytes, apply: bool = False, **extra: Any) -> Any:
    data = text.encode() if isinstance(text, str) else text
    name = extra.pop("name", "items.csv")
    response = ctx["client"].post(
        f"{ctx['base']}/import",
        {"file": SimpleUploadedFile(name, data), "apply": "true" if apply else "", **extra},
    )
    assert response.status_code == 200, response.content
    return response.json()


def items(ctx: dict[str, Any]) -> dict[str, Item]:
    with org_context(ctx["org"]):
        return {i.code: i for i in Item.objects.filter(deleted_at__isnull=True)}


def csv_for(ctx: dict[str, Any]) -> str:
    code = ctx["sales"].code
    return CSV.replace(",4000", f",{code}")


def test_dry_run_writes_nothing_then_import_creates(ctx: dict[str, Any]) -> None:
    dry = upload(ctx, csv_for(ctx))
    assert dry["applied"] is False and dry["counts"]["create"] == 2, dry["rows"]
    assert dry["columns"]["Sale price"] == "sales_price"
    assert items(ctx) == {}
    done = upload(ctx, csv_for(ctx), apply=True)
    assert done["counts"]["create"] == 2
    made = items(ctx)
    chair = made["CH-100"]
    assert (chair.sku, chair.barcode, chair.sales_price) == (
        "CH-OAK",
        "0012345678905",
        Decimal("150.0000"),
    )
    assert chair.category is not None and chair.category.name == "Chairs"
    assert chair.sales_account_id == ctx["sales"].pk


def test_reimport_of_the_export_changes_nothing(ctx: dict[str, Any]) -> None:
    upload(ctx, csv_for(ctx), apply=True)
    exported = ctx["client"].get(f"{ctx['base']}/export", {"kind": "csv"})
    assert exported.status_code == 200
    again = upload(ctx, exported.content, apply=True, name="items.csv")
    assert again["counts"] == {"create": 0, "update": 0, "unchanged": 2, "error": 0}
    assert len(items(ctx)) == 2


def test_blank_keeps_clear_empties_and_sku_matches(ctx: dict[str, Any]) -> None:
    upload(ctx, csv_for(ctx), apply=True)
    report = upload(ctx, "SKU,Name,Barcode,Cost\nch-oak,Oak chair (new),__CLEAR__,\n", apply=True)
    assert report["counts"]["update"] == 1, report["rows"]
    chair = items(ctx)["CH-100"]
    assert (chair.name, chair.barcode, chair.purchase_price) == (
        "Oak chair (new)",
        None,
        Decimal("93.0000"),
    )
    assert report["rows"][0]["changes"]["name"] == ["Oak dining chair", "Oak chair (new)"]


def test_names_never_match_and_bad_cells_are_reported(ctx: dict[str, Any]) -> None:
    upload(ctx, csv_for(ctx), apply=True)
    report = upload(
        ctx,
        "Code,Name,Type,Sale price,Sales account,Category\n"
        "NEW-1,Oak dining chair,gadget,abc,9999,Tables\n"
        "NEW-2,,service,,,\n",
    )
    first, second = report["rows"]
    assert first["action"] == "error"
    assert {e["field"] for e in first["errors"]} == {
        "type",
        "sales_price",
        "sales_account",
        "category",
    }
    assert second["action"] == "error" and second["errors"][0]["field"] == "name"


def test_xlsx_export_reads_back(ctx: dict[str, Any]) -> None:
    upload(ctx, csv_for(ctx), apply=True)
    exported = ctx["client"].get(f"{ctx['base']}/export", {"kind": "xlsx", "q": "CH-100"})
    sheet = load_workbook(io.BytesIO(exported.content)).active
    assert sheet is not None
    rows = list(sheet.values)
    assert rows[0][:3] == ("Code", "SKU", "Name")
    assert rows[1][0] == "CH-100" and len(rows) == 2
    again = upload(ctx, exported.content, apply=True, name="items.xlsx")
    assert again["counts"]["unchanged"] == 1
