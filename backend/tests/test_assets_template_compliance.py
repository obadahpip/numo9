"""I-04-T11 — client depreciation template fixtures (compliance suite):
tests/fixtures/compliance/depreciation_templates/*.yaml.

Each template file of the fixture is imported as the client would (parse → validate → draft →
publish, both as the CSV pair and as one XLSX), then:

- a new asset of every category starts from the template's defaults (deliverable acceptance:
  the client furniture template → Class 8, declining balance 20 %);
- the worked example is reproduced to the cent by the import self-test, and by the I-02
  depreciation runs: a new asset built from the defaults with the example's cost and in-service
  date is previewed to each year end (each year's run recorded before the next), and every
  year's charge and closing net book value equal the example — "output = worked example".
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from numo9.assets.creation import apply_type_defaults
from numo9.assets.models import AssetType, FixedAsset
from numo9.assets.runs import preview
from numo9.assets.template_parser import parse_template
from numo9.assets.template_validation import validate_template
from numo9.assets.templates import create_draft, publish
from numo9.tenancy.context import org_context

from .asset_helpers import org_with_chart
from .depreciation_helpers import recorded_run
from .template_helpers import FIXTURES, furniture_xlsx

pytestmark = [pytest.mark.django_db, pytest.mark.compliance]

DOCUMENT: dict[str, Any] = yaml.safe_load(
    (FIXTURES / "client_furniture.yaml").read_text(encoding="utf-8")
)
TEMPLATES = DOCUMENT["templates"]
D = Decimal


def _published(org: Any, spec: dict[str, Any], *, xlsx: bool) -> Any:
    if xlsx:
        parsed = parse_template(furniture_xlsx(), f"{spec['name']}.xlsx")
    else:
        parsed = parse_template(
            (FIXTURES / spec["classes"]).read_bytes(),
            spec["classes"],
            example_data=(FIXTURES / spec["example"]).read_bytes(),
            example_filename=spec["example"],
        )
    report = validate_template(parsed, spec["tax_year"])
    assert parsed.problems == [] and report.errors == [], [e.as_json() for e in report.errors]
    assert len(report.rows) == spec["rows"]
    with org_context(org):
        draft = create_draft(parsed, report, tax_year=spec["tax_year"], organisation=org)
        result = draft.self_test or {}
        assert result.get("status") == "passed", result
        return publish(draft)


def _new_asset(org: Any, key: str, cost: str, day: str) -> FixedAsset:
    kind = AssetType._base_manager.get(organisation=org, template_key=key)
    with org_context(org):
        asset = FixedAsset(
            organisation=org,
            name=f"New {kind.name}",
            asset_type=kind,
            cost=D(cost),
            purchase_date=dt.date.fromisoformat(day),
            in_service_date=dt.date.fromisoformat(day),
        )
        apply_type_defaults(asset)
        return asset


@pytest.mark.parametrize("xlsx", [False, True], ids=["csv", "xlsx"])
@pytest.mark.parametrize("spec", TEMPLATES, ids=[t["name"] for t in TEMPLATES])
def test_new_assets_start_from_the_template(spec: dict[str, Any], xlsx: bool) -> None:
    org = org_with_chart()
    _published(org, spec, xlsx=xlsx)
    for key, expected in spec["defaults"].items():
        asset = _new_asset(org, key, "1000.00", f"{spec['tax_year']}-07-01")
        rate = f"{asset.book_rate:.2f}" if asset.book_rate is not None else None
        got = {
            "book_method": asset.book_method,
            "book_rate": rate,
            "useful_life_months": asset.useful_life_months,
            "cca_class": asset.cca_class.class_no if asset.cca_class else None,
            "half_year_rule": asset.half_year_rule,
        }
        assert got == expected, key


@pytest.mark.parametrize("spec", TEMPLATES, ids=[t["name"] for t in TEMPLATES])
def test_output_equals_the_worked_example(spec: dict[str, Any]) -> None:
    org = org_with_chart()
    _published(org, spec, xlsx=False)
    example = spec["worked_example"]
    asset = _new_asset(org, example["category"], example["cost"], example["in_service_date"])
    with org_context(org):
        asset.status = "registered"
        asset.save()
    for year in example["years"]:
        year_end = dt.date(year["year"], 12, 31)
        shown = preview(org, year_end, today=dt.date(2100, 1, 1))
        [line] = [line for line in shown.lines if line.asset_id == asset.pk]
        assert (f"{line.amount:.2f}", f"{line.closing_nbv:.2f}") == (
            year["charge"],
            year["closing_nbv"],
        ), year["year"]
        recorded_run(org, year_end, shown)


def test_fixture_files_exist_and_are_marked_unconfirmed() -> None:
    for spec in TEMPLATES:
        assert spec["confirmed"] is False  # the client's real files are still to come
        for name in (spec["classes"], spec["example"]):
            assert Path(FIXTURES / name).is_file(), name
