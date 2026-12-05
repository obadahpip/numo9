"""H-11-T14: the client's EOQ worked example (Agreement 9.1(b)) — the deliverable's acceptance
"EOQ output = client's worked example". Until the client sends its formula and example,
tests/fixtures/inventory/eoq/client_example.yaml is empty and this test is an expected failure
(``xfail``, strict: a pass without removing the marker fails the run). Checklist to load the
client formula and flip the test: the fixture's header and docs/specs/eoq-client-formula.md."""

from __future__ import annotations

import datetime as dt
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pytest
import yaml
from django.core.management import call_command

from numo9.formulas import services
from numo9.inventory.eoq_formulas import EOQ_KEY
from numo9.inventory.suggestions import round_up
from numo9.tenancy.models import Organisation
from tests.auth_helpers import make_user
from tests.inventory_helpers import tracked_item

pytestmark = pytest.mark.django_db
FIXTURE = Path(__file__).parent / "fixtures" / "inventory" / "eoq" / "client_example.yaml"


def test_fixture_is_present_and_names_its_status() -> None:
    data = yaml.safe_load(FIXTURE.read_text(encoding="utf-8"))
    assert data["status"] in {"awaiting_client", "received"}
    assert data["formula"]["key"] == EOQ_KEY


@pytest.mark.xfail(reason="awaiting client EOQ worked example", strict=True)
def test_client_worked_example_matches_the_approved_client_formula() -> None:
    data = yaml.safe_load(FIXTURE.read_text(encoding="utf-8"))
    assert data["status"] == "received", "client EOQ material not received yet"
    example = data["example"]
    make_user("keyer@numo9.ca")
    make_user("approver@numo9.ca")
    call_command(
        "load_formula", str(FIXTURE), author="keyer@numo9.ca", approver="approver@numo9.ca"
    )
    effective = data["formula"]["effective_from"]
    formula = services.resolve(
        EOQ_KEY, on=__import__("datetime").date.fromisoformat(str(effective))
    )
    assert formula is not None and not formula.is_default
    result = services.evaluate_version(formula, example["inputs"]).value
    expected = Decimal(str(example["expected_eoq"]))
    assert result.quantize(expected, rounding=ROUND_HALF_UP) == expected
    if example.get("expected_qty") is not None:
        item = tracked_item(Organisation.objects.create(name="Example Co."), "EX-1")
        moq = Decimal(str(example["moq"])) if example.get("moq") else None
        assert round_up(result, item, moq) == Decimal(str(example["expected_qty"]))


def test_load_formula_command_loads_and_approves_a_client_version(tmp_path: Path) -> None:
    """The checklist's step 3 on a stand-in formula (not the client's)."""
    data = yaml.safe_load(FIXTURE.read_text(encoding="utf-8"))
    platform = services.resolve(EOQ_KEY)
    assert platform is not None
    data["formula"].update(
        expression="sqrt(2*D*S/H)", inputs=platform.inputs, effective_from="2026-11-12",
        source_note="Stand-in for the checklist test",
    )  # fmt: skip
    path = tmp_path / "client.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    make_user("keyer@numo9.ca")
    make_user("approver@numo9.ca")
    from django.core.management.base import CommandError

    with pytest.raises(CommandError, match="another person must approve"):
        call_command("load_formula", str(path), author="keyer@numo9.ca", approver="keyer@numo9.ca")
    call_command("load_formula", str(path), author="keyer@numo9.ca", approver="approver@numo9.ca")
    loaded = services.resolve(EOQ_KEY, on=dt.date(2026, 12, 1))
    assert loaded is not None and (loaded.version, loaded.status) == (2, "approved")
    assert loaded.approved_by is not None and loaded.approved_by.email == "approver@numo9.ca"
    assert loaded.source_note == "Stand-in for the checklist test"
    assert services.resolve(EOQ_KEY, on=dt.date(2026, 11, 11)) == platform
