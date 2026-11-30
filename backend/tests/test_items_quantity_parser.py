"""H-02-T06 — the quantity parser: "2 box", "2bx", "24" → (quantity, unit) using unit codes,
aliases and names.

Acceptance: the shared fixtures (``tests/fixtures/items/quantity_parser.json``, also read by the
grid's vitest mirror) pass against an organisation's default units.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from numo9.items.models import DEFAULT_UNITS, Unit
from numo9.items.quantities import (
    QuantityError,
    QuantityParser,
    UnknownUnit,
    aliases_of,
    parse_quantity,
)
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db

FIXTURES = json.loads(
    (Path(__file__).parent / "fixtures" / "items" / "quantity_parser.json").read_text("utf-8")
)["cases"]


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.mark.parametrize("case", FIXTURES, ids=[repr(c["input"]) for c in FIXTURES])
def test_parser_fixtures(org: Organisation, case: dict[str, Any]) -> None:
    with org_context(org):
        if "error" in case:
            with pytest.raises(QuantityError) as refused:
                parse_quantity(case["input"], org)
            assert refused.value.code == case["error"]
            assert refused.value.message
            return
        parsed = parse_quantity(case["input"], org)
    assert parsed.quantity == Decimal(case["quantity"])
    assert (parsed.unit.code if parsed.unit is not None else None) == case["unit"]


def test_an_unknown_unit_names_the_text_typed(org: Organisation) -> None:
    with org_context(org), pytest.raises(UnknownUnit) as refused:
        parse_quantity("2 crate", org)
    assert refused.value.typed == "crate"
    assert "crate" in refused.value.message


def test_custom_units_are_recognised_by_code_and_name(org: Organisation) -> None:
    with org_context(org):
        Unit(organisation=org, code="plt", name_i18n={"en-ca": "Pallet"}).save()
        assert parse_quantity("3 plt", org).unit.code == "plt"
        assert parse_quantity("3 pallets", org).unit.code == "plt"


def test_a_custom_code_wins_over_a_built_in_alias(org: Organisation) -> None:
    with org_context(org):
        Unit(organisation=org, code="pc", name_i18n={"en-ca": "Parcel"}).save()
        assert parse_quantity("2 pc", org).unit.code == "pc"
        assert parse_quantity("2 pcs", org).unit.code == "ea"  # still the alias of each


def test_french_names_are_recognised(org: Organisation) -> None:
    with org_context(org):
        box = Unit.objects.get(code="box")
        box.name_i18n = {"en-ca": "Box", "fr-ca": "Boîte"}
        box.save()
        assert parse_quantity("2 boîtes", org).unit.code == "box"


def test_removed_units_are_not_recognised(org: Organisation) -> None:
    with org_context(org):
        unit = Unit(organisation=org, code="plt", name_i18n={"en-ca": "Pallet"})
        unit.save()
        unit.soft_delete()
        with pytest.raises(UnknownUnit):
            parse_quantity("1 plt", org)


def test_aliases_list_the_short_forms_and_names(org: Organisation) -> None:
    with org_context(org):
        box = Unit.objects.get(code="box")
    tokens = aliases_of(box)
    assert {"bx", "boxes", "box"} - {"box"} <= set(tokens)
    assert "box" not in tokens  # the code itself is not an alias


def test_a_parser_can_be_built_from_given_units(org: Organisation) -> None:
    with org_context(org):
        parser = QuantityParser(Unit.objects.filter(code__in=["box", "ea"]))
    assert parser.parse("2bx").unit.code == "box"
    with pytest.raises(UnknownUnit):
        parser.parse("2 kg")


def test_the_shared_fixture_lists_the_aliases_the_api_sends(org: Organisation) -> None:
    """The grid's mirror (H-02-T13) parses with these units: they must match the server's."""
    shared = json.loads(
        (Path(__file__).parent / "fixtures" / "items" / "quantity_parser.json").read_text("utf-8")
    )["units"]
    with org_context(org):
        units = {u.code: u for u in Unit.objects.all()}
    assert [u["code"] for u in shared] == [code for code, _, _ in DEFAULT_UNITS]
    for row in shared:
        assert row["aliases"] == aliases_of(units[row["code"]]), row["code"]
