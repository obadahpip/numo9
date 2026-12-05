"""Cell patches with an optimistic version and a cell-level merge (L-01-T09).

The browser saves a worksheet by **patches**: ``{base_version, changes: [{cell, set, force}]}`` —
the version it last saw and, per cell, the complete new stored form (``set``: a literal, a
``{f, v, z, c}`` object, or ``null`` to clear the cell). ``apply_patch``:

1. locks the sheet's ``CellData`` row (``SELECT … FOR UPDATE``: patches of one sheet queue);
2. validates every change first (address and stored form, ``numo9.sheets.cells``) — one bad
   change refuses the whole patch, nothing written;
3. the **cell-level merge**: a cell another patch changed after ``base_version`` is a **conflict**
   unless the change is ``force`` ("Keep mine") or already equals what is stored — a conflicting
   change is not applied and is returned with the stored value and who saved it; every other change
   is applied (two people editing different cells: both saved);
4. when something changed: ``version`` + 1, a ``CellChange`` row (version, cells, author), the
   server engine recalculates the workbook and stores the formula cells' values (``v``) of this
   sheet — the authoritative values (ADR-0013);
5. returns the new version, the applied cells, the conflicts, ``remote`` — the cells others changed
   since ``base_version`` and the applied cells the server completed (a comment stamped with its
   author ``by`` and time ``at``), so the browser merges them — and the formula values of the sheet.

A ledger formula's account codes are bound to the accounts' ids (``a``, ``numo9.sheets.accounts``,
L-02-T03): a code the stored cell already bound keeps its account; ``a`` sent by a browser is
ignored, like ``v``.

A comment (``c``) whose text is new or changed is stamped with the saver's name and the time; an
unchanged comment keeps its stamp.

A saved change clears the workbook's sign-offs (L-03-T05, ``signoffs_cleared``).

A read-only workbook (L-03 period lock; a deleted workbook) refuses patches.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .accounts import bind, literal_codes
from .cells import is_blank, validate_cell
from .ledger import Chart
from .locking import assert_unlocked
from .models import CellChange, CellData, SheetsError, Worksheet
from .recalc import formula_values, workbook_cells
from .signoff import clear_signoffs

MAX_CHANGES = 20_000


@dataclass
class Conflict:
    cell: str
    theirs: Any
    by: str
    at: str


@dataclass
class PatchResult:
    version: int
    applied: list[str] = field(default_factory=list)
    conflicts: list[Conflict] = field(default_factory=list)
    remote: dict[str, Any] = field(default_factory=dict)
    values: dict[str, Any] = field(default_factory=dict)
    #: The change cleared the workbook's sign-offs (L-03-T05).
    signoffs_cleared: bool = False


class PatchError(ValidationError):
    """A refused patch: ``problems`` lists every bad change (cell, code, message)."""

    def __init__(self, problems: list[dict[str, str]]) -> None:
        super().__init__(
            _("Some changes can't be saved; nothing was changed."), code="sheets.patch.invalid"
        )
        self.problems = problems


def _clean(value: Any) -> Any:
    """The stored form of a change: ``None`` for a blank cell; formula values are the server's."""
    if is_blank(value):
        return None
    if isinstance(value, dict):
        value = {k: v for k, v in value.items() if v is not None}
        if "f" in value:
            value.pop("v", None)  # recalculated below
            value.pop("a", None)  # account references: bound by the server (L-02-T03)
        if not value:
            return None
    return value


def _person(user: Any) -> str:
    if user is None:
        return ""
    return str(getattr(user, "name", "") or getattr(user, "email", "") or "")


def _stamp(value: Any, current: Any, user: Any) -> Any:
    """A new or changed comment gets its author and time; an unchanged one keeps its stamp."""
    if not isinstance(value, dict) or "c" not in value:
        return value
    comment = dict(value["c"])
    before = current.get("c") if isinstance(current, dict) else None
    if isinstance(before, dict) and before.get("text") == comment.get("text"):
        comment = {**comment, **{k: before[k] for k in ("by", "at") if k in before}}
    else:
        comment["by"] = _person(user)
        comment["at"] = timezone.now().isoformat(timespec="seconds")
    return {**value, "c": comment}


def literal_codes_of(cell: Any) -> list[str]:
    if isinstance(cell, dict) and "f" in cell:
        return literal_codes(str(cell["f"]))
    return []


def apply_patch(
    sheet: Worksheet, base_version: int, changes: list[dict[str, Any]], user: Any = None
) -> PatchResult:
    """Apply ``changes`` made on ``base_version`` of ``sheet`` (module docstring)."""
    if sheet.workbook.read_only or sheet.deleted_at is not None:
        raise SheetsError.on("cells", _("This sheet is read-only."), "sheets.workbook.read_only")
    assert_unlocked(sheet.workbook, user)  # L-03-T06: a locked GL period
    if len(changes) > MAX_CHANGES:
        raise PatchError(
            [
                {
                    "cell": "",
                    "code": "sheets.patch.too_many",
                    "message": str(_("Too many changes in one save.")),
                }
            ]
        )
    problems: list[dict[str, str]] = []
    wanted: dict[str, tuple[Any, bool]] = {}
    for change in changes:
        where = str(change.get("cell", ""))
        value = _clean(change.get("set"))
        try:
            if value is not None:
                validate_cell(where, value)
            else:
                validate_cell(where, 0)  # the address alone
        except ValidationError as error:
            problems.append(
                {"cell": where, "code": str(error.code), "message": " ".join(error.messages)}
            )
            continue
        wanted[where] = (value, bool(change.get("force")))
    if problems:
        raise PatchError(problems)

    with transaction.atomic():
        data = CellData.objects.select_for_update().get(worksheet=sheet)
        if base_version < 0 or base_version > data.version:
            raise SheetsError.on(
                "base_version",
                _("The sheet's version %(version)s is unknown; reload the sheet."),
                "sheets.patch.version",
                version=base_version,
            )
        later = list(
            CellChange.objects.filter(worksheet=sheet, version__gt=base_version)
            .select_related("created_by")
            .order_by("version")
        )
        changed_by: dict[str, CellChange] = {}
        for patch in later:
            for where in patch.cells:
                changed_by[where] = patch
        cells = dict(data.cells)
        result = PatchResult(version=data.version)
        stamped: dict[str, bool] = {}
        chart: Chart | None = None
        for where, (value, force) in wanted.items():
            current = cells.get(where)
            if where in changed_by and not force and _clean(current) != value:
                patch = changed_by[where]
                result.conflicts.append(
                    Conflict(
                        where, current, _person(patch.created_by), patch.created_at.isoformat()
                    )
                )
                continue
            if _clean(current) == value:
                continue
            if value is None:
                cells.pop(where, None)
            else:
                cells[where] = _stamp(value, current, user)
                if cells[where] != value:
                    stamped[where] = True
                if literal_codes_of(cells[where]):
                    chart = chart or Chart(sheet.organisation)
                    cells[where] = bind(cells[where], current, chart)
            result.applied.append(where)
        if len(cells) > 50_000:
            from .cells import validate_cells

            validate_cells(cells)  # raises sheets.cells.too_many
        if result.applied:
            workbook = sheet.workbook
            everything = workbook_cells(workbook)
            everything[sheet.name] = cells
            values = formula_values(workbook, everything).get(sheet.name, {})
            for where, value in values.items():
                cell = cells.get(where)
                if isinstance(cell, dict) and "f" in cell:
                    cells[where] = {**cell, "v": value}
            data.cells = cells
            data.version += 1
            data.updated_by = user
            data.save()
            CellChange(
                organisation_id=sheet.organisation_id,
                worksheet=sheet,
                version=data.version,
                cells=sorted(result.applied),
                created_by=user,
            ).save()
            type(workbook)._base_manager.filter(pk=workbook.pk).update(updated_by=user)
            result.version = data.version
            result.signoffs_cleared = clear_signoffs(workbook, user)
        mine = set(result.applied)
        result.remote = {
            where: data.cells.get(where)
            for where in changed_by
            if where not in mine and where not in {c.cell for c in result.conflicts}
        }
        for where in stamped:
            result.remote[where] = data.cells.get(where)
        result.values = {
            where: cell["v"]
            for where, cell in data.cells.items()
            if isinstance(cell, dict) and "f" in cell and "v" in cell
        }
    return result


def changes_since(sheet: Worksheet, version: int) -> dict[str, Any]:
    """The current stored form of every cell changed after ``version`` (polling / reconnect)."""
    data = CellData.objects.get(worksheet=sheet)
    touched: set[str] = set()
    for cells in CellChange.objects.filter(worksheet=sheet, version__gt=version).values_list(
        "cells", flat=True
    ):
        touched.update(cells)
    return {where: data.cells.get(where) for where in sorted(touched)}
