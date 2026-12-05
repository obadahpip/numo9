"""FN-05-T15 — client finance KPI fixtures (tests/fixtures/analytics/client_finance_kpis.yaml):
"KPIs match client formulas once supplied".

The client's finance KPI material is **not yet received** (docs/analytics/client-kpis.md, Finance
KPIs): every client case is xfail (strict) — reported, and a case that passed on a Numo9 default
would fail the run. Once ``material.status`` is ``received`` the marks disappear and each case uses
H-13's check (the client's formulas loaded by an author and a different approver, the KPI resolving
to the client's version, the worked example matched exactly). The default finance fixtures pass in
``test_finance_kpis_defaults.py``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from numo9.kpis.client_formulas import read_material
from numo9.kpis.models import KpiDefinition
from tests.test_kpis_client_fixtures import check_case

pytestmark = pytest.mark.django_db
FIXTURE = Path(__file__).parent / "fixtures" / "analytics" / "client_finance_kpis.yaml"
PENDING = "client finance KPI material not yet received (docs/analytics/client-kpis.md, FN-05)"


def _cases() -> list[Any]:
    data = yaml.safe_load(FIXTURE.read_text("utf-8"))
    received = (data.get("material") or {}).get("status") == "received"
    marks = [] if received else [pytest.mark.xfail(strict=True, reason=PENDING)]
    return [pytest.param(case, marks=marks, id=case["id"]) for case in data.get("cases") or []]


CASES = _cases()


def test_fixture_file_is_well_formed() -> None:
    material = read_material(FIXTURE)
    keys = set(KpiDefinition.objects.filter(group="finance").values_list("key", flat=True))
    assert len(keys) == 7
    assert {case.values[0]["kpi"] for case in CASES} >= keys  # a case for every finance KPI
    if not material.received:
        assert material.formulas == [] and all(c.marks for c in CASES)


@pytest.mark.parametrize("case", CASES)
def test_client_case(case: dict[str, Any]) -> None:
    check_case(read_material(FIXTURE), case)
