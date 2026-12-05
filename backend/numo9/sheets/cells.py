"""Cell addresses and the stored cell form (L-01-T03; spec §1 of the sheets formula language).

A worksheet's cells are one sparse JSON object keyed by address (``"B3"``). A cell is a literal
scalar (number, text, boolean) or an object with ``f`` (formula, starts with ``=``), ``v`` (the
literal or the formula's cached value), ``z`` (number format), ``c`` (comment) and ``a`` (the
accounts a ledger formula names, ``{code: account public id}``, written by the server —
L-02-T03). Absent keys are blank. ``validate_cells`` checks a whole sheet; ``validate_cell`` one
cell (the patch service, T09).
"""

from __future__ import annotations

import math
import re
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

#: Sheet limits (spec §1): 10,000 rows × 200 columns (A1 … GR10000).
MAX_ROWS = 10_000
MAX_COLS = 200
#: At most this many non-blank cells in one worksheet (a 200 × 250 block).
MAX_FILLED_CELLS = 50_000
#: Text in a cell (Excel's limit), a formula, a comment.
MAX_TEXT = 32_767
MAX_FORMULA = 8_192
MAX_COMMENT = 2_000
FORMATS = ("general", "number", "currency", "percent", "date", "text")

ADDRESS = re.compile(r"^([A-Z]{1,3})([1-9][0-9]{0,6})$")
CELL_KEYS = frozenset({"f", "v", "z", "c", "a"})
#: At most this many account references (``a``, L-02-T03) in one cell.
MAX_ACCOUNT_REFS = 50


def column_number(letters: str) -> int:
    """``A`` → 1, ``Z`` → 26, ``AA`` → 27."""
    number = 0
    for letter in letters.upper():
        number = number * 26 + (ord(letter) - 64)
    return number


def column_letters(number: int) -> str:
    """1 → ``A``, 27 → ``AA``."""
    letters = ""
    while number > 0:
        number, rest = divmod(number - 1, 26)
        letters = chr(65 + rest) + letters
    return letters


def parse_address(address: str) -> tuple[int, int] | None:
    """``"B3"`` → (row 3, column 2); None when malformed or outside the sheet limits."""
    match = ADDRESS.match(address)
    if not match:
        return None
    row, col = int(match.group(2)), column_number(match.group(1))
    if row > MAX_ROWS or col > MAX_COLS:
        return None
    return row, col


def address(row: int, col: int) -> str:
    return f"{column_letters(col)}{row}"


def _error(message: Any, code: str, **params: Any) -> ValidationError:
    return ValidationError(message, code=code, params=params or None)


def _check_value(value: Any, where: str) -> None:
    if isinstance(value, bool):
        return
    if isinstance(value, int | float):
        if isinstance(value, float) and not math.isfinite(value):
            raise _error(_("%(cell)s: a number must be finite."), "sheets.cell.number", cell=where)
        return
    if isinstance(value, str):
        if len(value) > MAX_TEXT:
            raise _error(
                _("%(cell)s: text is limited to %(max)s characters."),
                "sheets.cell.text_too_long",
                cell=where,
                max=MAX_TEXT,
            )
        return
    if isinstance(value, dict) and set(value) <= {"error", "path"}:
        return  # a cached error value of a formula
    raise _error(_("%(cell)s: unknown value."), "sheets.cell.value", cell=where)


def validate_cell(where: str, cell: Any) -> None:
    """Refuse a cell that isn't in the stored form (spec §1)."""
    if parse_address(where) is None:
        raise _error(
            _("%(cell)s isn't a cell address inside A1:GR10000."), "sheets.cell.address", cell=where
        )
    if not isinstance(cell, dict):
        if isinstance(cell, dict | list) or cell is None:
            raise _error(_("%(cell)s: unknown value."), "sheets.cell.value", cell=where)
        _check_value(cell, where)
        return
    unknown = set(cell) - CELL_KEYS
    if unknown:
        raise _error(_("%(cell)s: unknown value."), "sheets.cell.value", cell=where)
    if "f" in cell:
        formula = cell["f"]
        if not isinstance(formula, str) or not formula.startswith("="):
            raise _error(_("%(cell)s: a formula starts with =."), "sheets.cell.formula", cell=where)
        if len(formula) > MAX_FORMULA:
            raise _error(
                _("%(cell)s: a formula is limited to %(max)s characters."),
                "sheets.cell.formula_too_long",
                cell=where,
                max=MAX_FORMULA,
            )
    if "v" in cell:
        _check_value(cell["v"], where)
    if "a" in cell:
        refs = cell["a"]
        if (
            "f" not in cell
            or not isinstance(refs, dict)
            or len(refs) > MAX_ACCOUNT_REFS
            or not all(
                isinstance(k, str) and 0 < len(k) <= 40 and isinstance(v, str) and len(v) <= 40
                for k, v in refs.items()
            )
        ):
            raise _error(
                _("%(cell)s: unknown account references."), "sheets.cell.accounts", cell=where
            )
    if "z" in cell and cell["z"] not in FORMATS:
        raise _error(_("%(cell)s: unknown number format."), "sheets.cell.format", cell=where)
    if "c" in cell:
        comment = cell["c"]
        if (
            not isinstance(comment, dict)
            or not isinstance(comment.get("text"), str)
            or not comment["text"].strip()
            or len(comment["text"]) > MAX_COMMENT
        ):
            raise _error(
                _("%(cell)s: a comment has 1 to %(max)s characters."),
                "sheets.cell.comment",
                cell=where,
                max=MAX_COMMENT,
            )


def validate_cells(cells: Any) -> None:
    """Refuse a sheet's cells that aren't a ``{address: cell}`` object within the limits."""
    if not isinstance(cells, dict):
        raise _error(_("The cells must be an object keyed by cell address."), "sheets.cells.shape")
    if len(cells) > MAX_FILLED_CELLS:
        raise _error(
            _("A sheet holds at most %(max)s filled cells."),
            "sheets.cells.too_many",
            max=MAX_FILLED_CELLS,
        )
    for where, cell in cells.items():
        validate_cell(where, cell)


def is_blank(cell: Any) -> bool:
    """A stored cell that carries nothing (an empty object is never stored)."""
    if cell is None or cell == "":
        return True
    return isinstance(cell, dict) and not cell
