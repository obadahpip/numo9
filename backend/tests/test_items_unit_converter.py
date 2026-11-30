"""H-02-T05 — ``UnitConverter``: path search over the item's conversions, then the global ones;
loops with different factors refused; the factor and the path returned.

Acceptance: 2 box → 24 each; case (= 2 box) → 24 each via the path case → box → ea; a loop is
refused; property: converting a → b → a gives 1 (within precision).
"""

from __future__ import annotations

from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.items.models import Item, ItemsError, Unit, UnitConversion
from numo9.items.units import (
    ConversionLoop,
    NoConversion,
    UnitConverter,
    base_quantity,
)
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def units(org: Organisation) -> dict[str, Unit]:
    with org_context(org):
        return {u.code: u for u in Unit.objects.filter(deleted_at__isnull=True)}


def make_item(org: Organisation, code: str = "CH-100") -> Item:
    with org_context(org):
        item = Item(organisation=org, code=code, name="Oak dining chair")
        item.save()
        return item


def conversion(
    org: Organisation, source: str, target: str, factor: str, item: Item | None = None
) -> UnitConversion:
    found = units(org)
    with org_context(org):
        row = UnitConversion(
            organisation=org,
            item=item,
            from_unit=found[source],
            to_unit=found[target],
            factor=Decimal(factor),
        )
        row.save()
        return row


def convert(org: Organisation, item: Item | None, source: str, target: str) -> Any:
    found = units(org)
    with org_context(org):
        return UnitConverter(org, item).convert(found[source], found[target])


# ---- acceptance ---------------------------------------------------------------------------------


def test_two_boxes_are_twenty_four_each(org: Organisation) -> None:
    chair = make_item(org)
    conversion(org, "box", "ea", "12", chair)
    found = convert(org, chair, "box", "ea")
    assert found.factor == Decimal("12")
    assert found.convert("2") == 24
    assert found.path_codes == ["box", "ea"]


def test_a_case_of_two_boxes_is_twenty_four_each_via_the_path(org: Organisation) -> None:
    chair = make_item(org)
    conversion(org, "box", "ea", "12", chair)
    conversion(org, "case", "box", "2", chair)
    found = convert(org, chair, "case", "ea")
    assert found.factor == Decimal("24")
    assert found.convert(1) == 24
    assert found.path_codes == ["case", "box", "ea"]
    assert [s.factor for s in found.steps] == [Decimal("2"), Decimal("12")]


def test_backwards_through_the_chain(org: Organisation) -> None:
    chair = make_item(org)
    conversion(org, "box", "ea", "12", chair)
    conversion(org, "case", "box", "2", chair)
    found = convert(org, chair, "ea", "case")
    assert found.ratio == Fraction(1, 24)
    assert found.convert(48) == 2
    assert found.path_codes == ["ea", "box", "case"]


def test_a_loop_with_different_factors_is_refused_when_saved(org: Organisation) -> None:
    chair = make_item(org)
    conversion(org, "case", "box", "2", chair)
    conversion(org, "box", "ea", "12", chair)
    with pytest.raises(ItemsError) as refused:
        conversion(org, "case", "ea", "30", chair)  # 2 × 12 = 24, not 30
    error = refused.value.error_dict["factor"][0]
    assert error.code == "inventory.conversion.loop"
    assert "loops back" in str(error.message)
    # The same loop with the factor that agrees is only redundant: accepted.
    conversion(org, "case", "ea", "24", chair)
    assert convert(org, chair, "case", "ea").factor == Decimal("24")


def test_a_loop_found_while_converting_is_refused(org: Organisation) -> None:
    chair = make_item(org)
    conversion(org, "case", "box", "2", chair)
    conversion(org, "box", "ea", "12", chair)
    bad = conversion(org, "case", "ea", "24", chair)
    UnitConversion._base_manager.filter(pk=bad.pk).update(factor=Decimal("30"))  # bypass clean
    with pytest.raises(ConversionLoop) as refused:
        convert(org, chair, "case", "ea")
    assert refused.value.code == "inventory.conversion.loop"


def test_a_global_conversion_closing_a_loop_for_an_item_is_refused(org: Organisation) -> None:
    chair = make_item(org)
    conversion(org, "box", "ea", "12", chair)
    conversion(org, "case", "box", "2", chair)
    with pytest.raises(ItemsError) as refused:
        conversion(org, "case", "ea", "10")  # global: case and ea are both counts
    assert refused.value.error_dict["factor"][0].code == "inventory.conversion.loop"


def test_inverse_factors_rounded_to_six_decimals_agree(org: Organisation) -> None:
    chair = make_item(org)
    conversion(org, "box", "ea", "12", chair)
    conversion(org, "ea", "box", "0.083333", chair)  # 1/12 to 6 decimals: redundant, accepted
    assert convert(org, chair, "box", "ea").factor == Decimal("12")


# ---- search order -------------------------------------------------------------------------------


def test_global_conversions_apply_to_every_item(org: Organisation) -> None:
    flour = make_item(org, "FL-1")
    found = convert(org, flour, "kg", "g")
    assert found.factor == Decimal("1000")
    assert found.steps[0].item_specific is False
    assert convert(org, None, "g", "kg").factor == Decimal("0.001")


def test_the_items_conversion_wins_over_a_global_one(org: Organisation) -> None:
    eggs = make_item(org, "EG-1")
    conversion(org, "dz", "ea", "13", eggs)  # a baker's dozen for this item
    assert convert(org, eggs, "dz", "ea").factor == Decimal("13")
    assert convert(org, make_item(org, "EG-2"), "dz", "ea").factor == Decimal("12")


def test_item_conversions_are_followed_before_global_ones(org: Organisation) -> None:
    eggs = make_item(org, "EG-1")
    conversion(org, "case", "dz", "10", eggs)
    conversion(org, "case", "ea", "120", eggs)
    found = convert(org, eggs, "case", "ea")
    assert found.path_codes == ["case", "ea"]
    assert all(step.item_specific for step in found.steps)


def test_a_chain_may_mix_item_and_global_conversions(org: Organisation) -> None:
    flour = make_item(org, "FL-1")
    conversion(org, "pk", "kg", "25", flour)  # 1 bag (pack) = 25 kg: crosses dimensions
    found = convert(org, flour, "pk", "g")
    assert found.factor == Decimal("25000")
    assert found.path_codes == ["pk", "kg", "g"]


def test_another_items_conversions_are_not_used(org: Organisation) -> None:
    chair, table = make_item(org, "CH-1"), make_item(org, "TB-1")
    conversion(org, "box", "ea", "12", chair)
    with pytest.raises(NoConversion) as missing:
        convert(org, table, "box", "ea")
    assert missing.value.code == "inventory.unit.no_conversion"
    assert "box" in missing.value.message
    assert "ea" in missing.value.message
    assert "Units" in missing.value.message


def test_the_same_unit_is_factor_one(org: Organisation) -> None:
    found = convert(org, None, "ea", "ea")
    assert found.factor == 1
    assert found.path_codes == ["ea"]


def test_removed_conversions_are_ignored(org: Organisation) -> None:
    chair = make_item(org)
    row = conversion(org, "box", "ea", "12", chair)
    with org_context(org):
        row.soft_delete()
    with pytest.raises(NoConversion):
        convert(org, chair, "box", "ea")


# ---- rounding -----------------------------------------------------------------------------------


def test_base_quantity_rounds_half_up_and_keeps_the_residual() -> None:
    rounded, residual = base_quantity(Decimal("1"), Fraction(1, 3), 4)
    assert rounded == Decimal("0.3333")
    assert residual == Decimal("0.000033333333")
    rounded, residual = base_quantity(Decimal("2"), Fraction(12), 0)
    assert (rounded, residual) == (Decimal("24"), Decimal("0"))
    rounded, residual = base_quantity(Decimal("0.5"), Fraction(1), 0)
    assert (rounded, residual) == (Decimal("1"), Decimal("-0.5"))


# ---- property: a → b → a = 1 ---------------------------------------------------------------------

FACTORS = st.decimals(
    min_value=Decimal("0.000001"),
    max_value=Decimal("999999"),
    places=6,
    allow_nan=False,
    allow_infinity=False,
).filter(lambda d: d > 0)


@settings(
    max_examples=40,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(first=FACTORS, second=FACTORS, quantity=st.decimals(min_value=0, max_value=10**6, places=4))
def test_round_trip_is_one(
    org: Organisation, first: Decimal, second: Decimal, quantity: Decimal
) -> None:
    found = units(org)
    chain = [
        _Row(found["case"], found["box"], first),
        _Row(found["box"], found["ea"], second),
    ]
    converter = UnitConverter(org, _ITEM, chain)
    there = converter.convert(found["case"], found["ea"])
    back = converter.convert(found["ea"], found["case"])
    assert there.ratio * back.ratio == 1
    # Within precision: the Decimal factors multiply to 1 to 20 significant digits, and a
    # quantity converted there and back (rounded to 6 decimals each way) comes back within the
    # rounding of the smaller unit.
    assert abs(there.factor * back.factor - 1) < Decimal("1e-20")
    out, _ = base_quantity(quantity, there.ratio, 6)
    again, _ = base_quantity(out, back.ratio, 6)
    tolerance = Decimal("0.000001") * (1 + to_dec(back.ratio)) + Decimal("0.000001")
    assert abs(again - quantity) <= tolerance


def to_dec(ratio: Fraction) -> Decimal:
    return Decimal(ratio.numerator) / Decimal(ratio.denominator)


_ITEM = type("_Item", (), {"pk": 1, "code": "X", "name": "Probe"})()


class _Row:
    """A conversion as the converter reads it, without saving (fast property examples)."""

    def __init__(self, source: Unit, target: Unit, factor: Decimal) -> None:
        self.pk = None
        self.item_id = 1
        self.from_unit, self.to_unit = source, target
        self.from_unit_id, self.to_unit_id = source.pk, target.pk
        self.factor = factor
