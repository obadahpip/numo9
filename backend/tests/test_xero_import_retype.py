"""T-01-T16 — retyping rules: REFINED 1500 Inventory and the 5 intangibles flagged with reasons,
paired Accum. Amort. kept next to its asset, 3-digit system codes (610 / 800 / 820 / 960 …)
renumbered into the 4-digit scheme without clashing."""

from __future__ import annotations

from numo9.xero_import.mappers.coa import map_chart
from numo9.xero_import.mappers.retype import apply_rules, proposals_of
from tests.xero_import_helpers import parsed_fixture

MAPPINGS = apply_rules(map_chart(parsed_fixture("chart_of_accounts")))
BY_XERO = {m.xero_code: m for m in MAPPINGS}


def _kinds(code: str) -> list[str]:
    return [p["kind"] for p in proposals_of(BY_XERO[code])]


def test_inventory_and_five_intangibles_flagged() -> None:
    retyped = {m.xero_code: m.subtype for m in MAPPINGS if "retype" in _kinds(m.xero_code)}
    assert retyped == {
        "1500": "inventory",
        "1800": "intangible",
        "1810": "intangible",
        "1820": "intangible",
        "1830": "intangible",
        "1840": "intangible",
    }
    assert BY_XERO["1500"].system_role == "inventory"
    assert "Inventory account" in proposals_of(BY_XERO["1500"])[0]["reason"]
    assert BY_XERO["1720"].subtype == "fixed_asset"  # computer equipment stays tangible


def test_paired_accumulated_amortization_kept_next_to_its_asset() -> None:
    assert BY_XERO["1811"].source["pair_with"] == "1810" and "pair" in _kinds("1811")
    assert BY_XERO["1841"].source["pair_with"] == "1840"
    assert BY_XERO["1711"].source["pair_with"] == "1710" and _kinds("1711") == []


def test_three_digit_system_codes_renumbered() -> None:
    renumbered = {m.xero_code: m.code for m in MAPPINGS if "renumber" in _kinds(m.xero_code)}
    assert set(renumbered) == {"610", "800", "801", "803", "820", "840", "860", "877", "960"}
    assert renumbered["800"] == "2000" and renumbered["820"] == "2100"
    assert renumbered["960"] == "3200" and renumbered["840"] == "2901"  # 2900 is Shareholder Loan
    assert renumbered["610"] == "1101"  # 1100 is Short-term Investments
    codes = [m.code for m in MAPPINGS]
    assert len(codes) == len(set(codes))
    assert BY_XERO["820"].as_suggestion()["proposals"][0]["to"] == "2100"
