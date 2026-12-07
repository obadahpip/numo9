"""Automated evidence pull (T-02-T28): CI test results attached to the UAT rows they prove.

``parse_junit(stream, source)`` reads a JUnit XML report — pytest's ``--junitxml`` or
Playwright's ``junit`` reporter — into ``CaseResult`` items: the test id, the test file (mapped to
a repository path: pytest ``tests.test_x`` → ``backend/tests/test_x.py``; Playwright
``gap-27.spec.ts`` → ``frontend/e2e/gap-27.spec.ts``), the outcome, the duration and the **refs
it is tagged with**: ``uat_ref`` / ``gap`` properties (the conftest writes one per
``@pytest.mark.gap("gap-NN")`` / ``@pytest.mark.uat("D-03b-AC1")``) and any ``gap-NN`` or
``<deliverable>-AC<n>`` written in the test's name or class (Playwright ``@gap-27`` tags).

``attach(cases, runs, …)`` links each case to the rows of every given run that

- name its file in their script ("Automated: `backend/tests/test_x.py`") — matched by *file*, or
- carry one of its refs — matched by *tag*,

and stores the latest result per (row, source, test) with the CI run link and commit. Signed
runs are never changed. Results never change a row's status: the tester still decides; the
sheet shows the linked green (or red) run next to the row.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import IO, Any
from xml.etree.ElementTree import Element

from defusedxml import ElementTree
from django.db import transaction
from django.utils import timezone

from .audit import log
from .models import RunStatus, TestOutcome, TestSource, UATRow, UATRun, UATTestResult

AUTOMATED = re.compile(r"Automated: `([^`]+)`")
TAG = re.compile(r"\b(gap-\d{2}|[A-Z]{1,2}-\d{2}[a-z]?-AC\d{1,2})\b")
REF_PROPERTIES = frozenset({"uat_ref", "gap"})


@dataclass(frozen=True)
class CaseResult:
    source: str
    test_id: str
    file: str
    outcome: str
    duration: float
    refs: frozenset[str] = field(default_factory=frozenset)


def _file(source: str, classname: str, file_attr: str) -> str:
    if source == TestSource.PLAYWRIGHT:
        name = (file_attr or classname).strip()
        return f"frontend/e2e/{name}" if name else ""
    if file_attr:
        return file_attr if file_attr.startswith("backend/") else f"backend/{file_attr}"
    parts = [part for part in classname.split(".") if part]
    while parts and not parts[-1].startswith("test_"):
        parts.pop()  # drop test classes: tests.test_x.TestThing → tests.test_x
    return f"backend/{'/'.join(parts)}.py" if parts else ""


def _outcome(case: Element) -> str:
    if case.find("failure") is not None:
        return TestOutcome.FAILED
    if case.find("error") is not None:
        return TestOutcome.ERROR
    if case.find("skipped") is not None:
        return TestOutcome.SKIPPED
    return TestOutcome.PASSED


def parse_junit(stream: IO[bytes] | IO[str], source: str) -> list[CaseResult]:
    if source not in TestSource.values:
        raise ValueError(f"Unknown source {source!r}: use pytest or playwright.")
    text = stream.read()
    raw = text.encode() if isinstance(text, str) else text
    root = ElementTree.fromstring(raw)  # defusedxml: no entities, no external references
    cases: list[CaseResult] = []
    for case in root.iter("testcase"):
        classname = case.get("classname", "")
        name = case.get("name", "")
        refs = {
            prop.get("value", "")
            for prop in case.iter("property")
            if prop.get("name") in REF_PROPERTIES
        }
        refs |= set(TAG.findall(f"{classname} {name}"))
        try:
            duration = float(case.get("time") or 0)
        except ValueError:
            duration = 0.0
        cases.append(
            CaseResult(
                source=source,
                test_id=f"{classname}::{name}"[:500],
                file=_file(source, classname, case.get("file", "")),
                outcome=_outcome(case),
                duration=duration,
                refs=frozenset(ref for ref in refs if ref),
            )
        )
    return cases


@dataclass
class AttachResult:
    cases: int = 0
    linked: int = 0
    rows: int = 0
    runs: list[str] = field(default_factory=list)


def _index(run: UATRun) -> tuple[dict[str, list[UATRow]], dict[str, UATRow]]:
    by_file: dict[str, list[UATRow]] = defaultdict(list)
    by_ref: dict[str, UATRow] = {}
    for row in run.rows.all():
        by_ref[row.ref] = row
        for path in AUTOMATED.findall(row.test_data):
            by_file[path].append(row)
    return by_file, by_ref


@transaction.atomic
def attach(
    cases: Iterable[CaseResult],
    runs: Iterable[UATRun],
    *,
    run_url: str = "",
    commit: str = "",
    actor: Any = None,
) -> AttachResult:
    cases = list(cases)
    result = AttachResult(cases=len(cases))
    now = timezone.now()
    for run in runs:
        if run.status != RunStatus.OPEN:
            continue  # a signed sheet is frozen
        by_file, by_ref = _index(run)
        touched: set[int] = set()
        linked = 0
        for case in cases:
            targets: dict[int, tuple[UATRow, str]] = {}
            for row in by_file.get(case.file, []):
                targets[row.pk] = (row, "file")
            for ref in case.refs:
                tagged = by_ref.get(ref)
                if tagged is not None:
                    targets[tagged.pk] = (tagged, "tag")
            for row, matched_by in targets.values():
                UATTestResult.objects.update_or_create(
                    row=row,
                    source=case.source,
                    test_id=case.test_id,
                    defaults={
                        "file": case.file[:300],
                        "outcome": case.outcome,
                        "duration": case.duration,
                        "matched_by": matched_by,
                        "run_url": run_url[:500],
                        "commit": commit[:40],
                        "recorded_at": now,
                    },
                )
                touched.add(row.pk)
                linked += 1
        if linked:
            log(
                "uat.results.attached",
                run,
                user=actor,
                meta={"links": linked, "rows": len(touched), "run_url": run_url, "commit": commit},
            )
        result.linked += linked
        result.rows += len(touched)
        result.runs.append(run.name)
    return result


def summary(results: Iterable[UATTestResult]) -> dict[str, Any]:
    """The row's CI evidence at a glance: counts per outcome and the latest run."""
    counts = dict.fromkeys(TestOutcome.values, 0)
    latest: UATTestResult | None = None
    for item in results:
        counts[item.outcome] += 1
        if latest is None or item.recorded_at > latest.recorded_at:
            latest = item
    return {
        **counts,
        "green": bool(latest) and counts["failed"] == 0 and counts["error"] == 0,
        "run_url": latest.run_url if latest else "",
        "commit": latest.commit if latest else "",
        "recorded_at": latest.recorded_at if latest else None,
    }
