"""L-01-T05 — circular references in the server engine: #CIRC with the cell path (the shared
vectors pin the paths, also run by the browser engine); a 10,000-cell ring never hangs."""

from __future__ import annotations

import time

from numo9.sheets.formula import recalculate
from numo9.sheets.formula.values import ErrorValue, to_json


def test_the_cell_path_is_named() -> None:
    values = recalculate({"Sheet1": {"A1": {"f": "=B1"}, "B1": {"f": "=A1"}, "C1": 5}})
    assert to_json(values[("Sheet1", "A1")]) == {"error": "#CIRC", "path": ["A1", "B1", "A1"]}


def test_a_ring_of_10000_cells_resolves_fast_with_paths_cut_after_10_steps() -> None:
    ring = {f"A{i}": {"f": f"=A{i % 10_000 + 1}"} for i in range(1, 10_001)}
    started = time.perf_counter()
    values = recalculate({"Sheet1": ring})
    elapsed = time.perf_counter() - started
    last = values[("Sheet1", "A10000")]
    assert isinstance(last, ErrorValue) and last.path == (
        "A10000",
        *(f"A{i}" for i in range(1, 11)),
        "…",
        "A10000",
    )
    assert elapsed < 2.0
