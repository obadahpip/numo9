"""H-13-T12 — client KPI acceptance fixtures (tests/fixtures/analytics/client_kpis.yaml): "each KPI
matches the client's source formula on a fixture".

The client's material is **not yet received**: every client case is marked xfail (strict) — it is
reported, and if one ever passed while the status is "not yet received" the run fails (strict),
so a client case can never pass on a Numo9 default. When the material arrives (``material.status:
received``, H-13-T11 procedure) the marks disappear: each case loads the file's client formulas
(author + a different approver, as ``load_client_kpis`` does), resolves the KPI's formula — which
must be the client's version, not the default — and must equal the worked example exactly (the
expected value's decimals)."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import pytest

from numo9.accounts.models import User
from numo9.formulas.services import evaluate_version, resolve
from numo9.kpis.client_formulas import load, read_material
from numo9.kpis.models import KpiDefinition

pytestmark = pytest.mark.django_db
FIXTURE = Path(__file__).parent / "fixtures" / "analytics" / "client_kpis.yaml"
PENDING = "client KPI material not yet received (Agreement 9.1(b); docs/analytics/client-kpis.md)"


def _cases() -> list[Any]:
    import yaml

    data = yaml.safe_load(FIXTURE.read_text("utf-8"))
    received = (data.get("material") or {}).get("status") == "received"
    marks = [] if received else [pytest.mark.xfail(strict=True, reason=PENDING)]
    return [pytest.param(case, marks=marks, id=case["id"]) for case in data.get("cases") or []]


CASES = _cases()


def test_fixture_file_is_well_formed() -> None:
    material = read_material(FIXTURE)  # the H-13-T11 schema checks
    keys = set(KpiDefinition.objects.filter(group="inventory").values_list("key", flat=True))
    assert {case.values[0]["kpi"] for case in CASES} >= keys  # a case for every starter KPI
    if not material.received:
        assert material.formulas == [] and all(c.marks for c in CASES)


def check_case(material: Any, case: dict[str, Any]) -> None:
    """The acceptance check of one client case (shared with the stand-in test below)."""
    if material.received:
        author = User.objects.create_user("client-kpis-author@tests.invalid", name="Author")
        approver = User.objects.create_user("client-kpis-approver@tests.invalid", name="Approver")
        load(material, author, approver)
    definition = KpiDefinition.objects.get(key=case["kpi"])
    formula = resolve(definition.formula_key)
    assert formula is not None
    assert not formula.is_default, "the client's formula isn't loaded: still the Numo9 default"
    assert case["inputs"] and case["expected"] is not None, "worked example not transcribed"
    expected = Decimal(str(case["expected"]))
    exponent = int(expected.as_tuple().exponent)
    value = evaluate_version(formula, case["inputs"]).value
    places = Decimal(1).scaleb(exponent)  # the decimals the client shows
    assert value.quantize(places, rounding=ROUND_HALF_UP) == expected, case["source"]


@pytest.mark.parametrize("case", CASES)
def test_client_case(case: dict[str, Any]) -> None:
    check_case(read_material(FIXTURE), case)


def test_cases_flip_once_the_material_is_received(tmp_path: Path) -> None:
    """The same check passes on a stand-in "received" file — the marks are all that changes."""
    import yaml

    stand_in = {
        "material": {"status": "received", "received_on": "2027-01-15", "reference": "stand-in"},
        "formulas": [
            {
                "kpi": "kpi.inventory.gross_margin_pct",
                "expression": "(R - C) / C * 100",
                "source": "stand-in p. 1",
            }
        ],  # fmt: skip
        "cases": [
            {
                "id": "x",
                "kpi": "kpi.inventory.gross_margin_pct",
                "source": "stand-in p. 1",
                "inputs": {"R": "150", "C": "100"},
                "expected": "50.0",
            }
        ],  # fmt: skip
    }
    path = tmp_path / "client_kpis.yaml"
    path.write_text(yaml.safe_dump(stand_in))
    material = read_material(path)
    check_case(material, material.cases[0])
