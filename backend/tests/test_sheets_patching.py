"""L-01-T09 — autosave patches: optimistic version and cell-level merge.

Acceptance: two users editing different cells → both saved. Also: the same cell → a conflict for
the second save (not applied, with the first one's value and name), the rest of that patch saved;
"Keep mine" (force) overwrites; an identical value is no conflict; a bad change refuses the whole
patch; the server computes and stores formula values (also across tabs); the change trail; a
read-only (deleted) workbook and an unknown version are refused; clearing; changes since a version.
"""

from __future__ import annotations

from typing import Any

import pytest

from numo9.accounts.models import User
from numo9.sheets.models import CellChange, CellData, SheetsError, Worksheet
from numo9.sheets.patching import PatchError, apply_patch, changes_since
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.sheet_helpers import first_sheet, workbook

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    book = workbook(org)
    return {
        "org": org,
        "book": book,
        "sheet": first_sheet(book),
        "ana": User.objects.create_user("ana@maple.ca", name="Ana Nguyen"),
        "sam": User.objects.create_user("sam@maple.ca", name="Sam Tremblay"),
    }


def patch(ctx: dict[str, Any], base: int, user: str, **cells: Any) -> Any:
    changes = [
        {"cell": where, "set": value[0], "force": True}
        if isinstance(value, tuple)
        else {"cell": where, "set": value}
        for where, value in cells.items()
    ]
    with org_context(ctx["org"]):
        return apply_patch(ctx["sheet"], base, changes, ctx[user])


def stored(ctx: dict[str, Any]) -> dict[str, Any]:
    with org_context(ctx["org"]):
        cells: dict[str, Any] = CellData.objects.get(worksheet=ctx["sheet"]).cells
        return cells


def test_two_users_editing_different_cells_are_both_saved(ctx: dict[str, Any]) -> None:
    first = patch(ctx, 0, "ana", A1=100)
    second = patch(ctx, 0, "sam", B1=200)  # Sam's browser still had version 0
    assert (first.version, first.applied, first.conflicts) == (1, ["A1"], [])
    assert (second.version, second.applied, second.conflicts) == (2, ["B1"], [])
    assert second.remote == {"A1": 100}  # Sam's browser merges Ana's cell
    assert stored(ctx) == {"A1": 100, "B1": 200}


def test_the_same_cell_is_a_conflict_for_the_second_save(ctx: dict[str, Any]) -> None:
    patch(ctx, 0, "ana", B3=37500)
    second = patch(ctx, 0, "sam", B3=37700, C3="Agrees to TB")
    assert second.applied == ["C3"]
    assert [(c.cell, c.theirs, c.by) for c in second.conflicts] == [("B3", 37500, "Ana Nguyen")]
    assert stored(ctx) == {"B3": 37500, "C3": "Agrees to TB"}
    # "Keep mine": the same change with force wins; "Use theirs" just drops the change.
    kept = patch(ctx, second.version, "sam", B3=(37700,))
    assert kept.applied == ["B3"] and stored(ctx)["B3"] == 37700
    # Ana now conflicts on B3 if she edits it from her old version
    again = patch(ctx, 1, "ana", B3=1)
    assert [c.cell for c in again.conflicts] == ["B3"] and again.conflicts[0].by == "Sam Tremblay"


def test_an_identical_value_is_no_conflict_and_changes_nothing(ctx: dict[str, Any]) -> None:
    patch(ctx, 0, "ana", A1="Rent")
    same = patch(ctx, 0, "sam", A1="Rent")
    assert (same.applied, same.conflicts, same.version) == ([], [], 1)
    with org_context(ctx["org"]):
        assert CellChange.objects.filter(worksheet=ctx["sheet"]).count() == 1


def test_a_bad_change_refuses_the_whole_patch(ctx: dict[str, Any]) -> None:
    with pytest.raises(PatchError) as refused:
        patch(ctx, 0, "ana", A1=1, A0=2, B1={"f": "SUM(A1)"})
    assert [(p["cell"], p["code"]) for p in refused.value.problems] == [
        ("A0", "sheets.cell.address"),
        ("B1", "sheets.cell.formula"),
    ]
    assert stored(ctx) == {}


def test_the_server_computes_and_stores_formula_values(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]):
        rates = Worksheet.add(ctx["book"], "Rates")
        apply_patch(rates, 0, [{"cell": "A1", "set": 0.13}], ctx["ana"])
    result = patch(
        ctx,
        0,
        "ana",
        A1=1000,
        A2={"f": "=A1*Rates!A1", "v": 999},  # a browser's cached value is not trusted
        A3={"f": "=A3+1"},
        A4={"f": "=SUM(A1:A2)", "z": "currency"},
    )
    cells = stored(ctx)
    assert cells["A2"] == {"f": "=A1*Rates!A1", "v": 130}
    assert cells["A3"]["v"] == {"error": "#CIRC", "path": ["A3", "A3"]}
    assert cells["A4"] == {"f": "=SUM(A1:A2)", "z": "currency", "v": 1130}
    assert result.values == {"A2": 130, "A3": cells["A3"]["v"], "A4": 1130}


def test_the_change_trail_and_changes_since(ctx: dict[str, Any]) -> None:
    patch(ctx, 0, "ana", A1=1, A2=2)
    patch(ctx, 1, "sam", A2=None, B1="x")
    with org_context(ctx["org"]):
        trail = list(
            CellChange.objects.filter(worksheet=ctx["sheet"]).values_list(
                "version", "cells", "created_by__name"
            )
        )
        assert trail == [(1, ["A1", "A2"], "Ana Nguyen"), (2, ["A2", "B1"], "Sam Tremblay")]
        assert changes_since(ctx["sheet"], 1) == {"A2": None, "B1": "x"}
        assert changes_since(ctx["sheet"], 2) == {}
    assert stored(ctx) == {"A1": 1, "B1": "x"}


def test_refused_on_a_read_only_workbook_or_an_unknown_version(ctx: dict[str, Any]) -> None:
    with pytest.raises(SheetsError) as unknown:
        patch(ctx, 5, "ana", A1=1)
    assert unknown.value.error_dict["base_version"][0].code == "sheets.patch.version"
    with org_context(ctx["org"]):
        ctx["book"].soft_delete()
        ctx["sheet"].refresh_from_db()
    with pytest.raises(SheetsError) as locked:
        patch(ctx, 0, "ana", A1=1)
    assert locked.value.error_dict["cells"][0].code == "sheets.workbook.read_only"


def test_a_comment_is_stamped_with_its_author_and_kept_on_value_changes(
    ctx: dict[str, Any],
) -> None:
    first = patch(ctx, 0, "ana", C3={"v": 42310, "c": {"text": "Agrees to the TB"}})
    comment = stored(ctx)["C3"]["c"]
    assert comment["by"] == "Ana Nguyen" and comment["at"]
    assert first.remote == {"C3": stored(ctx)["C3"]}  # the browser merges the stamp
    patch(ctx, 1, "sam", C3={"v": 42400, "c": {"text": "Agrees to the TB"}})
    assert stored(ctx)["C3"]["c"]["by"] == "Ana Nguyen"  # unchanged text keeps its author
    patch(ctx, 2, "sam", C3={"v": 42400, "c": {"text": "Agrees to the TB (restated)"}})
    assert stored(ctx)["C3"]["c"]["by"] == "Sam Tremblay"
