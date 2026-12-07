"""T-01-T19 — tax-code mapper: every REFINED rate (36) maps to effective-dated Numo9 codes or is
listed as needing a decision; pre-1 Jul 2019 MB RST and pre-1 Apr 2025 NS 15 % map to the old
versions; zero-rated vs exempt asked; non-recoverable PST split out; an expired rate never maps
to a current code for a document after its end date (Hypothesis over dates)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from numo9.xero_import.mappers.taxcodes import TaxMapping, code_for_date, map_rates
from tests.xero_import_helpers import parsed_fixture

MAPPINGS = map_rates(parsed_fixture("tax_rates"), home_province="ON")
BY_NAME = {m.name: m for m in MAPPINGS}


def _codes(name: str) -> list[tuple[str, int]]:
    return [(v.code, v.version) for v in BY_NAME[name].versions]


def test_every_rate_maps_or_needs_a_decision() -> None:
    assert len(MAPPINGS) == 36
    for m in MAPPINGS:
        assert m.versions or m.suggestion, m.name
    deciding = sorted(m.name for m in MAPPINGS if m.needs_decision)
    assert deciding == ["Exempt Sales (0%)", "Tax Exempt (0%)"]
    assert BY_NAME["Tax Exempt (0%)"].question == "zero_rated_or_exempt"
    assert BY_NAME["Exempt Sales (0%)"].suggestion == {"sales": "sales.exempt"}
    assert BY_NAME["Sales Tax on Imports (0%)"].suggestion == {"purchase": "purchase.out_of_scope"}


def test_codes_and_versions() -> None:
    assert _codes("ON HST 13% on Sales (13%)") == [("sales.ON.standard", 1)]
    assert _codes("MB GST/RST 13% (pre 1 July '19) on Sales (13%)") == [("sales.MB.standard", 1)]
    assert _codes("MB GST/RST 12% on Purchases (12%)") == [("purchase.MB.standard", 2)]
    assert _codes("NS HST 15% (pre 1 April '25) on Sales (15%)") == [("sales.NS.standard", 1)]
    assert _codes("NS HST 14% on Sales (14%)") == [("sales.NS.standard", 2)]
    assert _codes("QC GST/QST 14.975% on Sales (14.975%)") == [("sales.QC.standard", 1)]
    assert _codes("BC GST 5% on Sales (5%)") == [("sales.BC.gst", 1)]
    assert _codes("BC GST 5% on Purchases (5%)") == [("purchase.AB.standard", 1)]
    assert _codes("AB/NT/NU/YT GST 5% on Sales (5%)") == [("sales.AB.standard", 1)]
    bc = BY_NAME["BC GST/PST 12% on Purchases (12%)"]
    assert (bc.recoverable, bc.non_recoverable) == (Decimal("5.00"), Decimal("7.00"))
    assert "can't be recovered" in " ".join(bc.reasons)


def test_dated_mapping() -> None:
    old_ns = BY_NAME["NS HST 15% (pre 1 April '25) on Sales (15%)"]
    assert code_for_date(old_ns, dt.date(2025, 3, 31)).version == 1  # type: ignore[union-attr]
    assert code_for_date(old_ns, dt.date(2025, 4, 1)) is None  # never the current 14 % code
    old_mb = BY_NAME["MB GST/RST 13% (pre 1 July '19) on Purchases (13%)"]
    assert code_for_date(old_mb, dt.date(2026, 6, 3)) is None


@settings(max_examples=300, deadline=None)
@given(st.dates(dt.date(2008, 1, 1), dt.date(2035, 12, 31)), st.sampled_from(MAPPINGS))
def test_never_a_code_outside_its_dates(day: dt.date, mapping: TaxMapping) -> None:
    version = code_for_date(mapping, day)
    if version is not None:
        assert version.valid_from <= day
        assert version.valid_to is None or day <= version.valid_to
    ends = [v.valid_to for v in mapping.versions]
    if ends and all(end is not None and end < day for end in ends):
        assert version is None  # an expired rate never maps to a current code
