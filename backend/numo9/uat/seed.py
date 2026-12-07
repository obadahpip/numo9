"""Seed a UAT run from the Project Plan and the UAT scripts (T-02-T02).

``seed_run(...)`` creates the run (once, by name) and one row per Plan §3 criterion and §4 gap
row (``numo9.uat.plan``) plus one per script-defined row (``numo9.uat.scripts``), then copies each
script's steps, test data, expected result, gap refs, deep link and ``script_ref`` onto its row.

Idempotent: a second run with the same inputs creates 0 rows and changes 0 fields; when a script
or the Plan's wording changes, only the descriptive fields of the existing rows are refreshed —
results (status, tester, evidence, defect link, notes) are never touched, and rows are never
deleted (a criterion that left the Plan is reported as ``orphans`` for the platform owner to
review).

Rows of deliverables delivered in a later phase than the run's (French X-…, mobile Y-…, Phase 8
W-02/W-03 for a Phase 5 run) are left out; gap rows are always included (T-02: "all 1–61").
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from django.conf import settings
from django.db import transaction

from .audit import log
from .models import RowKind, RowSource, UATRow, UATRun
from .plan import COMPONENT_ORDER, PlanRow, component_of, phase_of, plan_rows
from .scripts import ScriptRow, read_scripts

DOCS = Path(settings.BASE_DIR).parent / "docs"
DESCRIPTIVE = (
    "component",
    "deliverable",
    "kind",
    "source",
    "criterion",
    "position",
    "script_ref",
    "steps",
    "test_data",
    "expected",
    "gap_refs",
    "deep_link",
)


@dataclass
class SeedResult:
    run: UATRun
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    skipped_later_phase: int = 0
    unscripted: list[str] = field(default_factory=list)
    orphans: list[str] = field(default_factory=list)


def _deliverable(ref: str) -> str:
    return ref.rsplit("-AC", 1)[0] if "-AC" in ref else ""


def _order(component: str) -> int:
    return (
        COMPONENT_ORDER.index(component) if component in COMPONENT_ORDER else len(COMPONENT_ORDER)
    )


def desired_rows(
    plan: list[PlanRow], scripts: list[ScriptRow], phases: dict[str, int], phase: int
) -> tuple[list[dict[str, Any]], int, list[str]]:
    """The rows the run should have (sheet order), how many were left out, unscripted refs."""
    by_ref = {row.ref: row for row in scripts}
    rows: list[dict[str, Any]] = []
    skipped = 0

    def later(deliverable: str) -> bool:
        return bool(deliverable) and phases.get(deliverable, 0) > phase

    for item in plan:
        if later(item.deliverable):
            skipped += 1
            continue
        rows.append(
            {
                "ref": item.ref,
                "component": item.component,
                "deliverable": item.deliverable,
                "kind": item.kind,
                "source": RowSource.PLAN,
                "criterion": item.criterion,
                "gap_refs": item.gap_refs,
            }
        )
    planned = {row["ref"] for row in rows} | {item.ref for item in plan}
    for script in scripts:
        if script.ref in planned:
            continue
        deliverable = _deliverable(script.ref)
        if later(deliverable):
            skipped += 1
            continue
        rows.append(
            {
                "ref": script.ref,
                "component": component_of(deliverable) if deliverable else "GAP",
                "deliverable": deliverable,
                "kind": RowKind.CRITERION if deliverable else RowKind.GAP,
                "source": RowSource.SCRIPT,
                "criterion": script.criterion,
                "gap_refs": "",
            }
        )
    unscripted: list[str] = []
    for row in rows:
        found = by_ref.get(row["ref"])
        if found is None:
            unscripted.append(row["ref"])
            row.update(script_ref="", steps="", test_data="", expected="", deep_link="")
            continue
        gaps = [g.strip() for g in (row["gap_refs"], found.gap_refs) if g.strip()]
        row.update(
            script_ref=found.script_ref,
            steps=found.steps,
            test_data=found.test_data,
            expected=found.expected,
            deep_link=found.deep_link,
            gap_refs=", ".join(dict.fromkeys(", ".join(gaps).split(", "))) if gaps else "",
        )
    # Stable sheet order: component (Plan §2), then Plan order, script-only rows after them.
    indexed = list(enumerate(rows))
    indexed.sort(
        key=lambda pair: (_order(pair[1]["component"]), pair[1]["source"] != "plan", pair[0])
    )
    ordered = []
    for position, (_index, row) in enumerate(indexed, start=1):
        row["position"] = position * 10
        ordered.append(row)
    return ordered, skipped, unscripted


@transaction.atomic
def seed_run(
    name: str,
    *,
    phase: int,
    environment: str = "staging",
    plan_path: Path | None = None,
    scripts_dir: Path | None = None,
    phase_plans_dir: Path | None = None,
    actor: Any = None,
) -> SeedResult:
    plan_path = plan_path or DOCS / "Numo9_Project_Plan.md"
    scripts_dir = scripts_dir or DOCS / "uat"
    phase_plans_dir = phase_plans_dir or DOCS / "phase_plans"
    run, _ = UATRun.objects.get_or_create(
        name=name, defaults={"phase": phase, "environment": environment, "created_by": actor}
    )
    plan = plan_rows(plan_path.read_text(encoding="utf-8"))
    scripts = read_scripts(scripts_dir, scripts_dir.parent)
    rows, skipped, unscripted = desired_rows(plan, scripts, phase_of(phase_plans_dir), run.phase)
    result = SeedResult(run=run, skipped_later_phase=skipped, unscripted=unscripted)
    existing = {row.ref: row for row in UATRow.objects.select_for_update().filter(run=run)}
    for values in rows:
        current = existing.pop(values["ref"], None)
        if current is None:
            UATRow.objects.create(run=run, **values)
            result.created += 1
            continue
        changed = [name for name in DESCRIPTIVE if getattr(current, name) != values[name]]
        if changed:
            for name in changed:
                setattr(current, name, values[name])
            current.save(update_fields=[*changed, "updated_at"])
            result.updated += 1
        else:
            result.unchanged += 1
    result.orphans = sorted(existing)
    if result.created or result.updated:
        log(
            "uat.run.seeded",
            run,
            user=actor,
            meta={"created": result.created, "updated": result.updated, "skipped": skipped},
        )
    return result
