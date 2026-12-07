"""T-01-T18 — GIFI suggestions: every REFINED account gets one (unmapped 0) with a confidence,
and ≥ 90 % equal the GIFI a reviewer expects from the Numo9 template (RC4088 lines)."""

from __future__ import annotations

import pytest

from numo9.xero_import.mappers.coa import map_chart
from numo9.xero_import.mappers.gifi import propose_gifi, suggest_gifi
from numo9.xero_import.mappers.retype import apply_rules
from tests.xero_import_helpers import parsed_fixture

pytestmark = pytest.mark.django_db
MAPPINGS = apply_rules(map_chart(parsed_fixture("chart_of_accounts")))

#: What a reviewer expects for REFINED's accounts (the Numo9 template's GIFI lines).
EXPECTED: dict[str, str] = {
    "1000": "1001",
    "610": "1062",
    "1200": "1063",
    "1210": "1071",
    "1300": "1484",
    "1400": "1483",
    "1500": "1121",
    "1700": "1600",
    "1710": "1787",
    "1711": "1788",
    "1720": "1774",
    "1721": "1775",
    "1730": "1742",
    "1731": "1743",
    "1740": "1740",
    "1741": "1741",
    "1750": "1918",
    "1751": "1919",
    "1760": "1680",
    "1761": "1681",
    "1800": "2012",
    "1810": "2018",
    "1820": "2026",
    "1821": "2027",
    "1830": "2016",
    "1840": "2010",
    "1841": "2011",
    "1900": "2300",
    "1930": "1486",
    "1970": "2420",
    "800": "2621",
    "801": "2620",
    "803": "2624",
    "820": "2680",
    "2200": "2620",
    "2210": "2961",
    "2220": "2770",
    "2400": "2680",
    "2500": "2707",
    "2700": "3143",
    "2800": "3141",
    "3400": "3500",
    "3410": "3520",
    "3500": "3541",
    "960": "3600",
    "4000": "8000",
    "4300": "8094",
    "4450": "8242",
    "5000": "8320",
    "5030": "8360",
    "5020": "8457",
    "5100": "9060",
    "5150": "8620",
    "5200": "8862",
    "5210": "8863",
    "5300": "8911",
    "5310": "9220",
    "5320": "9225",
    "5330": "8960",
    "5400": "8690",
    "5410": "9180",
    "5500": "8811",
    "5510": "9275",
    "5515": "8521",
    "5550": "8876",
    "5560": "8715",
    "5570": "8710",
    "5590": "8764",
    "5600": "8590",
    "5610": "8522",
    "5800": "8670",
    "5810": "8570",
    "5900": "8523",
    "5920": "9200",
    "7050": "9990",
    "7060": "9995",
}


def test_every_account_gets_a_suggestion_with_confidence() -> None:
    suggestions, unmapped = suggest_gifi(MAPPINGS)
    assert unmapped == 0 and len(suggestions) == 142
    assert all(0 < s.confidence <= 1 and s.gifi for s in suggestions)
    by_code = {s.xero_code: s for s in suggestions}
    assert by_code["820"].rule == "role" and by_code["1720"].rule == "template"


def test_ninety_percent_match_the_template_expectation() -> None:
    by_code = {s.xero_code: s.gifi for s in suggest_gifi(MAPPINGS)[0]}
    matched = [code for code, gifi in EXPECTED.items() if by_code.get(code) == gifi]
    misses = {code: (by_code.get(code), EXPECTED[code]) for code in EXPECTED if code not in matched}
    assert len(matched) / len(EXPECTED) >= 0.9, misses


def test_decisions_and_unmapped_count() -> None:
    from numo9.tenancy.context import org_context
    from numo9.tenancy.models import Organisation
    from numo9.xero_import.models import MappingDecision
    from tests.xero_import_helpers import fixture_batch

    org = Organisation.objects.create(name="Refined Interiors Inc.")
    batch = fixture_batch(org, {})
    with org_context(org):
        decisions, unmapped = propose_gifi(batch, MAPPINGS)
        assert unmapped == 0 and len(decisions) == 142
        assert (
            MappingDecision.objects.get(kind="gifi", source_key="5920").suggestion["gifi"] == "9200"
        )
