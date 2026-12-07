"""T-02-T07…T27 — the UAT test scripts in docs/uat/ load into the sheet.

Every script page parses (six columns, valid refs, steps and expected result present, no ref
scripted twice); each page holds only the components it is named for; every Plan criterion of a
component the page covers is scripted on it; refs a page defines itself (from the phase plan)
belong to deliverables that exist in the phase plans; the seed copies the script fields.
"""

from __future__ import annotations

import re

import pytest

from numo9.uat.plan import component_of, phase_of, plan_rows
from numo9.uat.scripts import read_scripts
from numo9.uat.seed import DOCS, seed_run

UAT = DOCS / "uat"
#: Script page → the components it covers (T-02-T07…T27).
PAGES: dict[str, set[str]] = {
    "component-a.md": {"A"},
    "component-u.md": {"U"},
    "component-v.md": {"V"},
    "component-b.md": {"B"},
    "component-c.md": {"C"},
    "component-d.md": {"D"},
    "component-e.md": {"E"},
    "component-f.md": {"F"},
    "component-g.md": {"G"},
    "component-h.md": {"H"},
    "component-fn.md": {"FN"},
    "component-i.md": {"I"},
    "component-j-l.md": {"J", "L"},
    "component-k.md": {"K"},
    "component-m-n.md": {"M", "N"},
    "component-o-p.md": {"O", "P"},
    "component-q-r-w.md": {"Q", "R", "W"},
    "component-t-s.md": {"T", "S"},
}
#: Gap-closure pages (T-02-T25…T27) → the gap rows they script.
GAP_PAGES: dict[str, range] = {
    "gaps-01-20.md": range(1, 21),
    "gaps-21-40.md": range(21, 41),
    "gaps-41-61.md": range(41, 62),
}
PLAN = plan_rows((DOCS / "Numo9_Project_Plan.md").read_text(encoding="utf-8"))
PHASES = phase_of(DOCS / "phase_plans")


def _page(script_ref: str) -> str:
    return script_ref.split("#", 1)[0].removeprefix("uat/")


def test_every_page_parses_and_is_listed() -> None:
    rows = read_scripts(UAT, DOCS)
    assert rows
    pages = {path.name for path in UAT.glob("*.md")} - {"index.md"}
    assert pages == set(PAGES) | set(GAP_PAGES)
    for row in rows:
        page = _page(row.script_ref)
        if row.ref.startswith("gap-"):
            assert int(row.ref[4:]) in GAP_PAGES[page], row.ref
        else:
            assert component_of(row.ref.rsplit("-AC", 1)[0]) in PAGES[page], row.ref


def test_plan_criteria_of_covered_components_are_scripted() -> None:
    scripted = {row.ref for row in read_scripts(UAT, DOCS)}
    covered = set().union(*PAGES.values())
    wanted = {
        row.ref for row in PLAN if row.component in covered and PHASES.get(row.deliverable, 0) <= 5
    }
    assert wanted - scripted == set()
    for numbers in GAP_PAGES.values():
        assert {f"gap-{n:02d}" for n in numbers} - scripted == set()


def test_script_rows_name_real_deliverables_and_tests() -> None:
    plan_refs = {row.ref for row in PLAN}
    backend = DOCS.parent / "backend"
    for row in read_scripts(UAT, DOCS):
        if row.ref not in plan_refs and not row.ref.startswith("gap-"):
            assert row.ref.rsplit("-AC", 1)[0] in PHASES, row.ref
        for path in re.findall(r"Automated: `([^`]+)`", row.test_data):
            assert (backend.parent / path).is_file(), f"{row.ref}: {path} doesn't exist"


def test_every_gap_row_has_a_check() -> None:
    covered = set().union(*GAP_PAGES.values())
    assert covered == set(range(1, 62))


@pytest.mark.django_db
def test_phase5_run_is_fully_scripted() -> None:
    """``uat_seed --check`` passes on the repository: every row of a Phase 5 run has a script."""
    result = seed_run("Phase 5 UAT", phase=5)
    assert result.unscripted == []
    assert result.run.rows.filter(kind="gap").count() == 61
    assert not result.run.rows.filter(steps="").exists()


@pytest.mark.django_db
def test_seed_copies_the_scripts() -> None:
    result = seed_run("Phase 5 UAT", phase=5)
    row = result.run.rows.get(ref="A-05-AC1")
    assert (
        row.script_ref
        == "uat/component-a.md#a-05-organisation-settings-fiscal-year-and-per-module-lock-dates"
    )
    assert row.deep_link == "/o/<org>/settings/lock-dates"
    assert "Automated: `backend/tests/test_orgsettings_lock_hooks.py`" in row.test_data
