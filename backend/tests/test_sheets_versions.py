"""L-03-T04 — sheet versions: snapshots on a save point (and sign-off, T05), restore as a copy.

Acceptance: versions are retained (later edits never change them); restore creates a copy and
leaves the workbook as it is. Also: the reason is required, numbering, the timeline API, a
version can't be changed, another workbook's version is a 404.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.test import Client

from numo9.sheets.models import CellData, SheetVersion
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.journal_helpers import people
from tests.sheet_helpers import first_sheet, workbook

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple Bakery Inc.")
    who = people(org)
    book = workbook(org, "Bank rec — Dec 2026", tags=["Bank"])
    sheet = first_sheet(book)
    client = Client()
    client.force_login(who["owner"])
    base = f"/api/v1/o/{org.public_id}/sheets/{book.public_id}"
    return {"org": org, "book": book, "sheet": sheet, "client": client, "base": base, **who}


def save(ctx: dict[str, Any], base_version: int, **cells: Any) -> None:
    response = ctx["client"].post(
        f"{ctx['base']}/tabs/{ctx['sheet'].public_id}/patch",
        {
            "base_version": base_version,
            "changes": [{"cell": k, "set": v} for k, v in cells.items()],
        },
        content_type="application/json",
    )
    assert response.status_code == 200, response.content


def save_point(ctx: dict[str, Any], note: str) -> Any:
    return ctx["client"].post(
        f"{ctx['base']}/versions", {"note": note}, content_type="application/json"
    )


def test_versions_are_retained_and_restore_makes_a_copy(ctx: dict[str, Any]) -> None:
    save(ctx, 0, A1="Balance per bank", B1=51002.12, B2={"f": "=B1*2"})
    first = save_point(ctx, "Before adjusting entries")
    assert first.status_code == 201, first.content
    assert first.json()["number"] == 1 and first.json()["reason"] == "save_point"
    save(ctx, 1, B1=100, C1="later")
    second = save_point(ctx, "After adjusting entries").json()
    assert second["number"] == 2

    timeline = ctx["client"].get(f"{ctx['base']}/versions").json()["results"]
    assert [(v["number"], v["note"], v["by"]) for v in timeline] == [
        (2, "After adjusting entries", "Dana Lee"),
        (1, "Before adjusting entries", "Dana Lee"),
    ]
    with org_context(ctx["org"]):
        v1 = SheetVersion.objects.get(workbook=ctx["book"], number=1)
    cells = v1.snapshot["tabs"][0]["cells"]
    assert cells["B1"] == 51002.12 and "C1" not in cells  # later edits never reach v1
    assert cells["B2"]["v"] == 102004.24

    restored = ctx["client"].post(f"{ctx['base']}/versions/{first.json()['id']}/restore")
    assert restored.status_code == 201, restored.content
    copy = restored.json()
    assert copy["name"] == "Bank rec — Dec 2026 (v1)" and copy["tags"] == ["Bank"]
    tab = copy["tabs"][0]["id"]
    body = ctx["client"].get(f"/api/v1/o/{ctx['org'].public_id}/sheets/{copy['id']}/tabs/{tab}")
    assert body.json()["cells"]["B1"] == 51002.12
    assert body.json()["values"]["B2"] == 102004.24
    with org_context(ctx["org"]):
        current = CellData.objects.get(worksheet=ctx["sheet"]).cells
    assert current["B1"] == 100 and current["C1"] == "later"  # the workbook is untouched
    again = ctx["client"].post(f"{ctx['base']}/versions/{first.json()['id']}/restore").json()
    assert again["name"] == "Bank rec — Dec 2026 (v1) (2)"


def test_a_save_point_needs_a_reason_and_a_version_never_changes(ctx: dict[str, Any]) -> None:
    assert save_point(ctx, "  ").status_code == 400
    assert save_point(ctx, "x" * 201).status_code == 400
    assert save_point(ctx, "Year-end").status_code == 201
    with org_context(ctx["org"]):
        version = SheetVersion.objects.get(workbook=ctx["book"])
        version.note = "rewritten"
        with pytest.raises(ValidationError):
            version.save()


def test_another_workbooks_version_is_404(ctx: dict[str, Any]) -> None:
    other = workbook(ctx["org"], "Other sheet")
    with org_context(ctx["org"]):
        from numo9.sheets.versions import snapshot

        theirs = snapshot(other, "save_point", "Theirs")
    response = ctx["client"].post(f"{ctx['base']}/versions/{theirs.public_id}/restore")
    assert response.status_code == 404
