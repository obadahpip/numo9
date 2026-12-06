"""N-04-T27 — every variable the statutory engine writes to the trace has a label in
"Explain this deduction" (``frontend/src/payroll/runs/traceLabels.ts``, en-CA + fr-CA) and a row
in the calculation reference (``docs/payroll/calculation-reference.md``).

Lines of an Ontario, a British Columbia and a Quebec employee (one a high earner reaching the
maxima) and a bonus run are calculated; the variables of their traces are collected.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command

from numo9.payroll import constants as constants_module
from numo9.payroll.models import PayRunLine
from numo9.payroll.offcycle import create_off_cycle_run
from numo9.payroll.population import create_regular_run
from numo9.payroll.statutory.orchestrator import calculate_run
from numo9.people import td1
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_run_helpers import PERIOD, employee, payroll_team, schedule

pytestmark = pytest.mark.django_db

ROOT = Path(__file__).resolve().parents[2]
LABELS = ROOT / "frontend/src/payroll/runs/traceLabels.ts"
DOC = ROOT / "docs/payroll/calculation-reference.md"
FR = ROOT / "frontend/messages/fr-CA.json"


def labelled(block: str) -> dict[str, str]:
    """``PI: tl.pi`` / ``"T2/P": tl.t2PerPeriod`` entries of a ``const <block>`` map →
    {variable: message key}."""
    text = LABELS.read_text(encoding="utf-8")
    body = text.split(f"const {block}: Record<string, MessageDescriptor> = {{", 1)[1]
    body = body.split("};", 1)[0]
    return dict(re.findall(r'^\s+"?([^":\s]+)"?: tl\.(\w+),', body, flags=re.MULTILINE))


def traced() -> set[tuple[str, str, str]]:
    constants_module.clear_cache()
    td1.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    team = payroll_team(org)
    sched = schedule(org)
    born = dt.date(1990, 3, 15)
    maya = employee(org, sched, "Maya", "Chen", date_of_birth=born, annual_salary=Decimal("5e6"))
    employee(org, sched, "Julien", "Tremblay", date_of_birth=born, province_of_employment="QC")
    employee(org, sched, "Priya", "Nair", date_of_birth=born, province_of_employment="BC")
    run = calculate_run(create_regular_run(sched, *PERIOD, user=team["dana"]))
    bonus = create_off_cycle_run(org, "bonus", dt.date(2026, 12, 18), workers=[maya])
    with org_context(org):
        from numo9.payroll.runs import add_item

        add_item(
            PayRunLine.objects.get(run=bonus), kind="earning", code="bonus", amount=Decimal("5000")
        )
    bonus = calculate_run(bonus)
    found: set[tuple[str, str, str]] = set()
    with org_context(org):
        for line in PayRunLine.objects.filter(run__in=[run, bonus]):
            trace: dict[str, Any] = line.trace or {}
            for entry in (trace.get("trace") or {}).get("entries") or []:
                found.add((line.province, str(entry["step"]), str(entry["variable"])))
    return found


def test_every_traced_variable_has_a_label_and_a_doc_row() -> None:
    general, quebec = labelled("VARIABLES"), labelled("QUEBEC")
    doc = DOC.read_text(encoding="utf-8")
    fr = json.loads(FR.read_text(encoding="utf-8"))["payroll"]["trace"]
    found = traced()
    steps = {step for _p, step, _v in found}
    assert {"cpp", "cpp2", "ei", "qpp", "qpp2", "qpip", "federal", "provincial", "bonus"} <= steps
    missing: list[str] = []
    for province, step, variable in sorted(found):
        if step == "inputs":  # rounding entries ("federal.per_period"): one generic label
            continue
        table = quebec if step == "provincial" and province == "QC" else general
        key = table.get(variable)
        if key is None:
            missing.append(f"{province} {step} {variable}: no label")
            continue
        if f"| `{variable}` |" not in doc:
            missing.append(f"{step} {variable}: not in the calculation reference")
        if not fr.get(key):
            missing.append(f"payroll.trace.{key}: no fr-CA text")
    assert missing == []
