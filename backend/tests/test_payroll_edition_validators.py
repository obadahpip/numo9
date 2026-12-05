"""N-12-T05 — semantic checks of an edition.

Acceptance: a wrong CPP maximum is flagged. Also: brackets ascending & contiguous from 0, open last
bracket, constants consistent, rates 0–1, YMPE < YAMPE, CPP2 / QPP / QPP2 / EI / QPIP maxima,
all 13 jurisdictions present, required / unknown / duplicate codes, claim codes contiguous.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from numo9.payroll.parser import RowError, parse_edition
from numo9.payroll.validators import validate_document
from tests.payroll_helpers import payload_bytes, payload_xlsx, sample_payload


def problems(change: Callable[[dict[str, Any]], None] | None = None) -> list[RowError]:
    payload = sample_payload()
    if change:
        change(payload)
    result = parse_edition(payload_bytes(payload), "e.json")
    assert result.document is not None, result.errors
    return validate_document(result.document)


def codes(change: Callable[[dict[str, Any]], None]) -> set[str]:
    return {e.code for e in problems(change)}


def statutory(payload: dict[str, Any], plan: str, code: str) -> dict[str, Any]:
    row: dict[str, Any] = next(
        r for r in payload["statutory"] if r["plan"] == plan and r["code"] == code
    )
    return row


def test_the_sample_edition_is_consistent() -> None:
    assert problems() == []


def test_wrong_cpp_maximum_is_flagged_with_its_row() -> None:
    payload = sample_payload()
    statutory(payload, "CPP", "max_contribution")["value"] = "4230.47"
    result = parse_edition(payload_xlsx(payload), "e.xlsx")
    assert result.document is not None
    errors = validate_document(result.document)
    assert len(errors) == 1
    error = errors[0]
    assert (error.sheet, error.row, error.field, error.code) == (
        "statutory",
        5,  # header row 1; CPP max_contribution is the 4th data row
        "value",
        "payroll.validate.maximum",
    )
    assert "4,230.45" in error.message


def test_within_a_cent_is_accepted() -> None:
    assert problems(lambda p: statutory(p, "CPP", "max_contribution").update(value="4230.46")) == []


@pytest.mark.parametrize(
    ("plan", "code", "value"),
    [
        ("CPP2", "max_contribution", "420.00"),
        ("QPP", "max_contribution", "4550.40"),  # 6.4 % instead of 6.3 %
        ("QPP2", "max_contribution", "400"),
        ("EI", "max_premium", "1100"),
        ("EI_QC", "max_premium", "1123.07"),
        ("QPIP", "max_employee", "449.08"),
        ("QPIP", "max_employer", "600"),
    ],
)
def test_other_maxima(plan: str, code: str, value: str) -> None:
    assert codes(lambda p: statutory(p, plan, code).update(value=value)) == {
        "payroll.validate.maximum"
    }


def test_ympe_below_yampe() -> None:
    found = codes(lambda p: statutory(p, "CPP2", "yampe").update(value="70000"))
    assert "payroll.validate.ympe" in found


def test_statutory_rate_must_be_a_fraction() -> None:
    found = codes(lambda p: statutory(p, "CPP", "rate").update(value="5.95"))
    assert "payroll.validate.rate" in found


def test_brackets_must_start_at_zero() -> None:
    assert "payroll.validate.first_bracket" in codes(lambda p: p["federal"][0].update(lower="1"))


def test_brackets_must_be_contiguous() -> None:
    assert "payroll.validate.brackets_gap" in codes(
        lambda p: p["federal"][1].update(upper="117000")
    )


def test_brackets_must_ascend() -> None:
    def swap(p: dict[str, Any]) -> None:
        p["federal"][1], p["federal"][2] = p["federal"][2], p["federal"][1]

    assert "payroll.validate.brackets_order" in codes(swap)


def test_last_bracket_is_open_and_only_the_last() -> None:
    assert "payroll.validate.last_bracket" in codes(
        lambda p: p["federal"][-1].update(upper="999999")
    )
    assert "payroll.validate.open_bracket" in codes(lambda p: p["federal"][0].update(upper=None))


def test_inconsistent_bracket_constant() -> None:
    errors = problems(lambda p: p["federal"][2].update(constant="9000"))
    # the third bracket, and the fourth (computed from the third's constant as given)
    assert [(e.sheet, e.row, e.field, e.code) for e in errors] == [
        ("federal", 3, "constant", "payroll.validate.constant"),
        ("federal", 4, "constant", "payroll.validate.constant"),
    ]
    assert "10,241" in errors[0].message


def test_every_province_and_territory_present() -> None:
    def drop_yukon(p: dict[str, Any]) -> None:
        p["provinces"] = [r for r in p["provinces"] if r["jurisdiction"] != "YT"]
        p["provincial_constants"] = [
            r for r in p["provincial_constants"] if r["jurisdiction"] != "YT"
        ]

    errors = problems(drop_yukon)
    assert {(e.code, "YT" in e.message) for e in errors} == {
        ("payroll.validate.jurisdiction_missing", True),
        ("payroll.validate.code_missing", True),
    }


def test_provincial_brackets_checked_per_province() -> None:
    def bad(p: dict[str, Any]) -> None:
        on = [r for r in p["provinces"] if r["jurisdiction"] == "ON"]
        on[1]["lower"] = "40000"

    errors = problems(bad)
    assert any(e.code == "payroll.validate.brackets_gap" and "ON" in e.message for e in errors)


def test_required_unknown_and_duplicate_codes() -> None:
    def change(p: dict[str, Any]) -> None:
        p["statutory"] = [
            r for r in p["statutory"] if not (r["plan"] == "EI" and r["code"] == "mie")
        ]
        p["misc"].append({"code": "cea_typo", "value": "1"})
        p["misc"].append({"code": "cea", "value": "1501"})
        p["statutory"].append({"plan": "CPP", "code": "colour", "value": "1"})

    found = codes(change)
    assert {
        "payroll.validate.code_missing",
        "payroll.validate.unknown_code",
        "payroll.validate.duplicate",
    } <= found


def test_federal_bpa_min_not_above_max() -> None:
    def change(p: dict[str, Any]) -> None:
        next(r for r in p["misc"] if r["code"] == "bpaf_min")["value"] = "20000"

    assert codes(change) == {"payroll.validate.bpaf"}


def test_claim_codes_contiguous() -> None:
    def gap(p: dict[str, Any]) -> None:
        p["claim_codes"] = [
            {
                "jurisdiction": "ON",
                "code": 1,
                "claim_from": "0",
                "claim_to": "12000",
                "tc": "12000",
            },
            {"jurisdiction": "ON", "code": 2, "claim_from": "12500", "tc": "12500"},
        ]

    assert codes(gap) == {"payroll.validate.claim_gap"}

    def ok(p: dict[str, Any]) -> None:
        p["claim_codes"] = [
            {"jurisdiction": "ON", "code": 1, "claim_from": "0", "claim_to": "12000", "tc": "1"},
            {"jurisdiction": "ON", "code": 2, "claim_from": "12000.01", "tc": "2"},
        ]

    assert codes(ok) == set()


def test_effective_date_in_tax_year() -> None:
    assert codes(lambda p: p["metadata"].update(effective_from="2027-01-01")) == {
        "payroll.validate.effective_year"
    }
