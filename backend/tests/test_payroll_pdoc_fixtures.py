"""N-04-T21 — the 40-scenario CRA (PDOC) payroll fixture set.

Checks the set itself, not the engine: 40 files covering the 13 jurisdictions, the four pay
frequencies and the cases the card lists; every scenario's ``input`` loads as the engine's
``CalcInput`` and agrees with what QA types into PDOC (``pdoc_entry``); the edition named is the
one in force on the pay date; and — the honesty rule of ``docs/payroll/pdoc-capture.md`` — a
scenario carries expected values only once captured from PDOC (``source`` ``pdoc``, capture
record and screenshots present); a pending scenario carries none.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from numo9.payroll.statutory.dto import CalcInput
from numo9.payroll.statutory.engine import OWNED_CODES

FIXTURES = Path(__file__).parent / "fixtures" / "compliance" / "payroll"
FILES = sorted(FIXTURES.glob("pdoc_2026_*.json"))
JURISDICTIONS = {"ON", "BC", "AB", "QC", "NS", "MB", "SK", "NB", "NL", "PE", "NT", "NU", "YT"}
PERIODS = {"weekly": 52, "bi-weekly": 26, "semi-monthly": 24, "monthly": 12}
REQUIRED_CASES = {
    "low income",
    "mid income",
    "high income",
    "CPP max crossing",
    "EI max crossing",
    "CPP2",
    "bonus",
    "TD1 non-default",
    "benefits",
    "january edition",
    "july edition",
}
CAPTURED = {"pdoc", "rq_webras"}
PENDING = "pending_pdoc_capture"
JULY = dt.date(2026, 7, 1)


def load(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


SCENARIOS = [load(path) for path in FILES]


def test_forty_scenarios_numbered_and_named_by_id() -> None:
    assert len(FILES) == 40
    numbers = []
    for path, data in zip(FILES, SCENARIOS, strict=True):
        assert data["id"] == path.stem
        match = re.fullmatch(r"pdoc_2026_(\d\d)_[a-z0-9_]+", path.stem)
        assert match, path.name
        numbers.append(int(match.group(1)))
    assert numbers == list(range(1, 41))


def test_set_covers_every_jurisdiction_frequency_and_case() -> None:
    assert {d["jurisdiction"] for d in SCENARIOS} == JURISDICTIONS
    assert {d["frequency"] for d in SCENARIOS} == set(PERIODS)
    covered = {case for d in SCENARIOS for case in d["covers"]}
    assert covered >= REQUIRED_CASES
    assert sum(d["jurisdiction"] == "QC" for d in SCENARIOS) >= 4


@pytest.mark.parametrize("data", SCENARIOS, ids=[d["id"] for d in SCENARIOS])
def test_input_loads_and_matches_the_pdoc_entry(data: dict[str, Any]) -> None:
    inputs = CalcInput.from_dict(data["input"])
    assert inputs.province == data["jurisdiction"]
    assert inputs.quebec == (data["jurisdiction"] == "QC")
    assert inputs.periods == PERIODS[data["frequency"]]
    assert inputs.tax_year == 2026
    expected_edition = "T4127 July 2026" if inputs.pay_date >= JULY else "T4127 January 2026"
    assert data["edition"] == expected_edition
    edition_tag = "july edition" if inputs.pay_date >= JULY else "january edition"
    assert edition_tag in data["covers"]

    entry = data["pdoc_entry"]
    step1, step2 = entry["step_1_employee_information"], entry["step_2_gross_income"]
    step3 = entry["step_3_additional_information"]
    assert step1["date_employee_is_paid"] == inputs.pay_date.isoformat()
    assert str(inputs.periods) in step1["pay_period_frequency"]
    salary = Decimal(step2["salary_or_wages_per_pay_period"])
    bonus = Decimal(step2.get("bonus", {}).get("current_bonus", "0"))
    benefits = sum(
        (Decimal(i["amount"]) for i in step2["other_items"] if "Taxable benefits" in i["field"]),
        Decimal("0"),
    )
    assert inputs.gross.bonus == bonus
    assert inputs.flags.bonus_method == (bonus > 0)
    assert inputs.gross.taxable_federal == salary + bonus + benefits
    assert inputs.gross.pensionable == salary + bonus + benefits
    ytd = step3["cpp_qpp"]
    assert Decimal(ytd["pensionable_earnings"]) == inputs.ytd.pensionable
    first = inputs.ytd.qpp if inputs.quebec else inputs.ytd.cpp
    second = inputs.ytd.qpp2 if inputs.quebec else inputs.ytd.cpp2
    assert (Decimal(ytd["contributions"]), Decimal(ytd["second_contributions"])) == (first, second)
    assert Decimal(step3["ei"]["premiums"]) == inputs.ytd.ei
    assert Decimal(step3["td1_federal_additional_deductions_per_pay"]) == inputs.td1.additional_tax
    assert inputs.td1.federal.code in {"0", "1"} and inputs.td1.provincial.code in {"0", "1"}


@pytest.mark.parametrize("data", SCENARIOS, ids=[d["id"] for d in SCENARIOS])
def test_expected_values_only_from_a_capture(data: dict[str, Any]) -> None:
    lines = data["expected_lines"]
    assert set(lines) <= OWNED_CODES - {"income_tax"}
    if data["jurisdiction"] == "QC":
        assert {"qpp", "qpip", "quebec_tax"} <= set(lines) and "cpp" not in lines
    else:
        assert {"cpp", "ei", "provincial_tax"} <= set(lines) and "qpp" not in lines
    if data["source"] == PENDING:
        assert data["expected"] == {} and data["expected_sources"] == {}
        assert not data["capture"]["captured_by"] and not data["capture"]["captured_on"]
        return
    assert data["source"] in CAPTURED
    assert set(data["expected"]) == set(lines)
    assert all(re.fullmatch(r"-?\d+\.\d\d", v) for v in data["expected"].values())
    assert set(data["expected_sources"].values()) <= CAPTURED
    capture = data["capture"]
    assert capture["captured_by"] and capture["captured_on"] and capture["pdoc_version"]
    for shot in capture["screenshots"]:
        assert (FIXTURES / shot).is_file(), f"{data['id']}: screenshot {shot} missing"
