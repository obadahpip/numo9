"""Tests for the direction-agnostic class check (X-01-T21)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))

from check_logical_css import check, fix_text, main, scan, scan_text  # noqa: E402


def test_physical_side_utilities_are_found_with_advice() -> None:
    source = (
        'export const A = () => <div className="ml-2 pr-4 text-right md:left-0 border-l-4 '
        'rounded-r hover:-mr-1 border-r-[7px] border-l-transparent">x</div>;'
    )
    found = [cls for cls, _ in scan_text(source)]
    assert sorted(found) == sorted(
        [
            "ml-2",
            "pr-4",
            "text-right",
            "left-0",
            "border-l-4",
            "rounded-r",
            "-mr-1",
            "border-r-[7px]",
            "border-l-transparent",
        ]
    )


def test_logical_utilities_and_prose_are_not_flagged() -> None:
    source = (
        '<div className="ms-2 pe-4 text-end start-0 border-s-4 rounded-e mt-2 px-3 inset-x-0">'
        "{fm(m.note)}</div>; const note = 'Turn left-handed mode on';"
        ' const url = "/o/left-panel";'
    )
    assert scan_text(source) == []


def test_fix_rewrites_to_logical_classes_and_keeps_rendering_in_ltr() -> None:
    source = (
        'cn("ml-2 mr-1 pl-5 pr-4 left-0 -right-1 text-left text-right border-l border-r-2 '
        'rounded-l rounded-r-lg float-left border-l-transparent", other)'
    )
    assert fix_text(source) == (
        'cn("ms-2 me-1 ps-5 pe-4 start-0 -end-1 text-start text-end border-s border-e-2 '
        'rounded-s rounded-e-lg float-start border-s-transparent", other)'
    )
    assert scan_text(fix_text(source)) == []


def test_ratchet_allows_the_baseline_and_rejects_more() -> None:
    found = {"a.tsx": [("ml-2", "ms-*"), ("pr-4", "pe-*")], "b.tsx": [("text-left", "start")]}
    assert check(found, {"a.tsx": 2, "b.tsx": 1}) == []
    errors = check(found, {"a.tsx": 1})
    assert len(errors) == 2
    assert errors[0].startswith("a.tsx: 2 physical-side class(es), 1 allowed")
    assert "b.tsx: 1 physical-side class(es), 0 allowed" in errors[1]


def test_design_system_has_no_physical_side_classes() -> None:
    found = scan()
    assert not [path for path in found if path.startswith("packages/")]


def test_repository_is_within_the_baseline() -> None:
    assert main([]) == 0
