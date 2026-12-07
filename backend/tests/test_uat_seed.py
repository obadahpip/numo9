"""T-02-T02 — ``uat_seed``: the Plan's §3 criteria and §4 gap rows (+ script rows) as UAT rows.

Acceptance: 61 gap rows + all component criteria created; re-run adds 0. Scripts' steps, test
data and expected results land on their rows; results are never overwritten by a re-seed; rows of
later phases are left out of an earlier phase's run; ``--check`` fails while a row is unscripted.
"""

from __future__ import annotations

from io import StringIO
from pathlib import Path

import pytest
from django.core.management import CommandError, call_command
from django.utils import timezone

from numo9.uat.models import UATRow, UATRun
from numo9.uat.plan import acceptance_text, criteria, gap_rows, plan_rows, split_clauses
from numo9.uat.scripts import ScriptError, read_scripts
from numo9.uat.seed import DOCS, seed_run
from tests.workspace_helpers import user

pytestmark = pytest.mark.django_db
PLAN = DOCS / "Numo9_Project_Plan.md"
HEADER = (
    "| Ref | Criterion | Steps | Test data | Expected result | Gap |\n|---|---|---|---|---|---|\n"
)


def _scripts(tmp_path: Path, body: str, name: str = "component-d.md") -> Path:
    directory = tmp_path / "uat"
    directory.mkdir(exist_ok=True)
    (directory / name).write_text(body, encoding="utf-8")
    return directory


def test_parser_units() -> None:
    assert split_clauses("a; b (c; d); e.") == ["a", "b (c; d)", "e"]
    assert acceptance_text("x — as v1.0. Acceptance unchanged (p; q).") == "p; q"
    assert acceptance_text("x. Acceptance unchanged plus: a cycle switch.") == "a cycle switch."
    assert acceptance_text("x. Added acceptance: paid.") == "paid."
    assert acceptance_text("**M-01 · x** — as v1.0. Acceptance unchanged.") == ""


def test_plan_gives_61_gap_rows_and_every_component_criterion() -> None:
    text = PLAN.read_text(encoding="utf-8")
    gaps = gap_rows(text)
    assert [row.ref for row in gaps] == [f"gap-{n:02d}" for n in range(1, 62)]
    assert gaps[26].closing_tasks == ("F-01", "F-07")
    assert "Never-locked accounts with full type list" in gaps[26].criterion
    found = {row.ref: row for row in criteria(text)}
    assert found["D-03b-AC1"].criterion == (
        "editing invoice 101 (CAD 1,130.00) to CAD 1,017.00 produces 101-1"
    )
    assert found["D-03b-AC2"].criterion == "AR for the contact changes by exactly −113.00"
    assert found["A-01-AC3"].component == "A" and found["J-01-AC2"].deliverable == "J-01"
    # Every component with acceptance text of its own has rows (M, R: "as v1.0" → scripts).
    components = {row.component for row in found.values()}
    assert components >= set("AUVBCDEFGHIJKLNOPQSTWXY")
    assert not any(ref.startswith(("M-", "R-")) for ref in found)


def test_seed_is_idempotent_and_phase_aware(tmp_path: Path) -> None:
    empty = tmp_path / "none"
    every = seed_run("All phases", phase=9, scripts_dir=empty)
    total = len(plan_rows(PLAN.read_text(encoding="utf-8")))
    assert every.created == total and every.skipped_later_phase == 0
    assert UATRow.objects.filter(run=every.run, kind="gap").count() == 61
    again = seed_run("All phases", phase=9, scripts_dir=empty)
    assert (again.created, again.updated, again.unchanged) == (0, 0, total)

    phase5 = seed_run("Phase 5 UAT", phase=5, scripts_dir=empty)
    refs = set(phase5.run.rows.values_list("ref", flat=True))
    assert {"D-03b-AC1", "G-09-AC1", "T-01-AC1", "gap-61"} <= refs
    assert not refs & {"X-01-AC1", "Y-01-AC1", "W-02-AC1", "W-03-AC1"}
    assert phase5.skipped_later_phase == 15
    first = phase5.run.rows.order_by("position").first()
    last = phase5.run.rows.order_by("position").last()
    assert first is not None and first.ref == "A-01-AC1"
    assert last is not None and last.ref == "gap-61"


def test_scripts_fill_rows_and_results_survive_a_reseed(tmp_path: Path) -> None:
    scripts = _scripts(
        tmp_path,
        "# Component D\n\n## D-03b · Invoice revisions\n\n"
        + HEADER
        + "| D-03b-AC1 | editing invoice 101 | 1. Open `/sales/invoices/101`<br>2. Edit the "
        "total | Invoice 101, CAD 1,130.00 | Invoice 101-1 saved | gap-07 |\n\n"
        "## M-01 · Employee master\n\n"
        + HEADER
        + "| M-01-AC1 | SIN masked on screen | 1. Open `/people` | — | Only the last 3 "
        "digits show | — |\n",
    )
    result = seed_run("Phase 5 UAT", phase=5, scripts_dir=scripts)
    row = UATRow.objects.get(run=result.run, ref="D-03b-AC1")
    assert row.source == "plan" and row.criterion.startswith("editing invoice 101 (CAD 1,130.00)")
    assert row.steps == "1. Open `/sales/invoices/101`\n2. Edit the total"
    assert row.deep_link == "/sales/invoices/101" and row.gap_refs == "gap-07"
    assert row.script_ref == "uat/component-d.md#d-03b-invoice-revisions"
    script_only = UATRow.objects.get(run=result.run, ref="M-01-AC1")
    assert (script_only.source, script_only.component, script_only.test_data) == ("script", "M", "")
    assert "D-03b-AC1" not in result.unscripted and "D-03b-AC2" in result.unscripted

    tester = user("tester@profitex.ca")
    row.status, row.tester, row.tested_at, row.notes = "passed", tester, timezone.now(), "ok"
    row.save()
    (scripts / "component-d.md").write_text(
        (scripts / "component-d.md").read_text().replace("Edit the total", "Edit the line"),
        encoding="utf-8",
    )
    again = seed_run("Phase 5 UAT", phase=5, scripts_dir=scripts)
    assert (again.created, again.updated) == (0, 1)
    row.refresh_from_db()
    assert row.status == "passed" and row.notes == "ok" and "Edit the line" in row.steps


def test_bad_scripts_are_named(tmp_path: Path) -> None:
    bad_ref = _scripts(tmp_path, "## X\n\n" + HEADER + "| D-3 | c | s | d | e | — |\n")
    with pytest.raises(ScriptError, match="component-d.md:5: 'D-3'"):
        read_scripts(bad_ref)
    twice = _scripts(
        tmp_path, "## Y\n\n" + HEADER + "| D-01-AC1 | c | s | d | e | — |\n", "component-e.md"
    )
    (twice / "component-d.md").write_text(
        "## X\n\n" + HEADER + "| D-01-AC1 | c | s | d | e | — |\n"
    )
    with pytest.raises(ScriptError, match="scripted twice"):
        read_scripts(twice)


def test_command(tmp_path: Path) -> None:
    out = StringIO()
    call_command(
        "uat_seed", "--name", "Phase 5 UAT", "--phase", "5", "--scripts", str(tmp_path), stdout=out
    )
    assert "created" in out.getvalue() and UATRun.objects.get(name="Phase 5 UAT").phase == 5
    out = StringIO()
    call_command(
        "uat_seed", "--name", "Phase 5 UAT", "--phase", "5", "--scripts", str(tmp_path), stdout=out
    )
    assert " 0 created, 0 updated" in out.getvalue()
    with pytest.raises(CommandError, match="Rows without a UAT script: A-01-AC1"):
        call_command(
            "uat_seed",
            "--name",
            "Phase 5 UAT",
            "--phase",
            "5",
            "--scripts",
            str(tmp_path),
            "--check",
        )
