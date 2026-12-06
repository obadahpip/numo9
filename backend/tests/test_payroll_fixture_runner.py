"""N-04-T22 — ``manage.py payroll_fixture_runner``.

Acceptance (CI): runs every fixture through the engine, prints the diff table (expected vs actual
per line) and exits non-zero on any cent difference; scenarios pending PDOC capture are listed as
"not compared" and fail only with ``--strict``.

The synthetic scenarios below carry expected values computed by hand here from the 2026 figures
of the card (CPP 5.95 %, exemption 3,500, maximum 4,230.45; CPP2 4 % YMPE 74,600 – YAMPE 85,000;
EI 1.63 %, maximum 1,123.07, employer 1.4 ×) — they test the runner, not CRA compliance.
"""

from __future__ import annotations

import copy
import io
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from numo9.payroll import constants as constants_module
from numo9.payroll import fixture_runner
from numo9.payroll.constants import constants_for
from numo9.payroll.statutory.dto import CalcInput
from numo9.people import td1

D = Decimal


@pytest.fixture
def editions(db: Any) -> None:
    constants_module.clear_cache()
    td1.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())


def scenario(sid: str, pay: str, *, periods: int, pay_date: str, **extra: Any) -> dict[str, Any]:
    amount = pay
    data: dict[str, Any] = {
        "id": sid,
        "title": f"synthetic {sid}",
        "source": "synthetic",
        "edition": "T4127 January 2026",
        "input": {
            "pay_date": pay_date,
            "province": "ON",
            "periods": periods,
            "gross": {
                "taxable_federal": amount,
                "taxable_provincial": amount,
                "pensionable": amount,
                "insurable": amount,
                "gross_cash": amount,
            },
            "td1": {
                "federal": {"jurisdiction": "FED", "code": "1"},
                "provincial": {"jurisdiction": "ON", "code": "1"},
            },
        },
    }
    data.update(extra)
    return data


def bi_weekly() -> dict[str, Any]:
    """Ontario, bi-weekly 2,615.38, first pay of the year.

    CPP: exemption 3,500 ÷ 26 = 134.615… → 134.61 (third decimal dropped);
         5.95 % × (2,615.38 − 134.61) = 147.605815 → 147.61 (employer the same).
    CPP2: year-to-date far below the YMPE → 0.00.
    EI: 1.63 % × 2,615.38 = 42.630694 → 42.63; employer 1.4 × 42.63 = 59.682 → 59.68.
    """
    expected = {
        "cpp": "147.61",
        "cpp2": "0.00",
        "ei": "42.63",
        "cpp_employer": "147.61",
        "ei_employer": "59.68",
    }
    return scenario(
        "syn_on_biweekly",
        "2615.38",
        periods=26,
        pay_date="2026-03-13",
        **{
            "expected": expected,
            "expected_lines": list(expected),
        },
    )


def max_crossing() -> dict[str, Any]:
    """Ontario, monthly 7,500.00, 9 earlier pays: YTD pensionable 67,500, CPP 3,860.10, EI
    1,100.25 (insurable 67,500).

    CPP: 5.95 % × (7,500 − 291.66) = 428.90 > room 4,230.45 − 3,860.10 = 370.35 → 370.35.
    CPP2: 4 % × (75,000 − 74,600) = 16.00 (employer the same).
    EI: 1.63 % × 7,500 = 122.25 > room 1,123.07 − 1,100.25 = 22.82 → 22.82;
        employer 1.4 × 22.82 = 31.948 → 31.95.
    """
    expected = {
        "cpp": "370.35",
        "cpp2": "16.00",
        "ei": "22.82",
        "cpp_employer": "370.35",
        "cpp2_employer": "16.00",
        "ei_employer": "31.95",
        "qpip": "0.00",  # a line the engine doesn't write counts as 0.00
    }
    data = scenario(
        "syn_on_monthly_max",
        "7500.00",
        periods=12,
        pay_date="2026-06-30",
        **{
            "expected": expected,
            "expected_lines": list(expected),
        },
    )
    data["input"]["ytd"] = {
        "tax_year": 2026,
        "pensionable": "67500.00",
        "insurable": "67500.00",
        "cpp": "3860.10",
        "ei": "1100.25",
    }
    return data


def pending() -> dict[str, Any]:
    data = scenario("syn_pending", "1500.00", periods=26, pay_date="2026-04-10")
    data.update(source="pending_pdoc_capture", expected={}, expected_lines=["cpp", "ei"])
    return data


def write(directory: Path, *scenarios: dict[str, Any]) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    for data in scenarios:
        (directory / f"{data['id']}.json").write_text(json.dumps(data), encoding="utf-8")
    return directory


def runner(*args: str) -> str:
    out = io.StringIO()
    try:
        call_command("payroll_fixture_runner", *args, stdout=out)
    except CommandError as error:
        error.output = out.getvalue()  # type: ignore[attr-defined]
        raise
    return out.getvalue()


def test_hand_computed_scenarios_pass(editions: None, tmp_path: Path) -> None:
    folder = write(tmp_path / "s", bi_weekly(), max_crossing())
    out = runner(str(folder), "--verbose")
    assert "[ok] syn_on_biweekly" in out and "[ok] syn_on_monthly_max" in out
    assert "  cpp                     370.35        370.35        0.00  ok" in out
    assert out.strip().endswith(
        "2 scenario(s): 2 passed, 0 failed, 0 error(s), 0 not compared (pending PDOC capture)."
    )


def test_one_cent_difference_fails_with_the_diff_table(editions: None, tmp_path: Path) -> None:
    wrong = bi_weekly()
    wrong["expected"]["ei"] = "42.64"
    folder = write(tmp_path / "s", wrong, max_crossing())
    with pytest.raises(CommandError, match="1 scenario\\(s\\) differ") as caught:
        runner(str(folder))
    out = caught.value.output  # type: ignore[attr-defined]
    assert "[FAIL] syn_on_biweekly" in out
    assert "  ei                       42.64         42.63       -0.01  DIFF" in out
    assert "  cpp                     147.61        147.61        0.00  ok" in out
    assert "[ok] syn_on_monthly_max" in out and "370.35" not in out  # passing: no rows


def test_pending_is_not_compared_and_strict_fails(editions: None, tmp_path: Path) -> None:
    folder = write(tmp_path / "s", bi_weekly(), pending())
    out = runner(str(folder))
    assert "[not compared] syn_pending" in out
    assert "1 passed, 0 failed, 0 error(s), 1 not compared" in out
    with pytest.raises(CommandError, match="--strict: 1 scenario\\(s\\) not compared"):
        runner(str(folder), "--strict")
    assert "1 passed" in runner(str(folder), "--strict", "--only", "biweekly")


def test_invalid_scenarios_are_errors(editions: None, tmp_path: Path) -> None:
    pending_with_values = pending()
    pending_with_values["expected"] = {"cpp": "1.00"}
    unknown_line = bi_weekly()
    unknown_line["id"] = "syn_unknown_line"
    unknown_line["expected"]["net_pay"] = "1.00"
    unknown_line["expected_lines"].append("net_pay")
    not_cents = bi_weekly()
    not_cents["id"] = "syn_not_cents"
    not_cents["expected"]["cpp"] = "147.605"
    missing_line = bi_weekly()
    missing_line["id"] = "syn_missing_line"
    del missing_line["expected"]["ei"]
    no_screenshot = copy.deepcopy(bi_weekly())
    no_screenshot.update(id="syn_no_screenshot", source="pdoc")
    no_screenshot["capture"] = {"screenshots": ["screenshots/none.png"]}
    folder = write(
        tmp_path / "s", pending_with_values, unknown_line, not_cents, missing_line, no_screenshot
    )
    with pytest.raises(CommandError, match="0 scenario\\(s\\) differ .*, 5 error\\(s\\)") as caught:
        runner(str(folder))
    out = caught.value.output  # type: ignore[attr-defined]
    assert "pending PDOC capture but has expected values" in out
    assert "unknown line(s) net_pay" in out
    assert "'147.605' is not an amount in cents" in out
    assert "expected value missing for ei" in out
    assert "screenshot screenshots/none.png missing" in out


def test_edition_mismatch_fails(editions: None, tmp_path: Path) -> None:
    july = bi_weekly()
    july["edition"] = "T4127 July 2026"  # captured under July; the pay date is in March
    with pytest.raises(CommandError):
        runner(str(write(tmp_path / "s", july)))


def test_no_edition_for_the_pay_date_is_an_error(editions: None, tmp_path: Path) -> None:
    old = bi_weekly()
    old["input"]["pay_date"] = "2019-03-15"
    with pytest.raises(CommandError, match="1 error"):
        runner(str(write(tmp_path / "s", old)))


def test_synthetic_scenarios_refused_in_the_cra_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fixture_runner, "DEFAULT_DIR", tmp_path)
    path = write(tmp_path, bi_weekly()) / "syn_on_biweekly.json"
    with pytest.raises(fixture_runner.FixtureError, match="don't belong in the CRA fixture set"):
        fixture_runner.load_scenario(path)


def test_no_scenario_found(db: Any, tmp_path: Path) -> None:
    with pytest.raises(CommandError, match="No payroll fixture scenario found"):
        runner(str(tmp_path))


def test_provincial_code_1_takes_the_edition_basic_amount(editions: None) -> None:
    inputs = CalcInput.from_dict(bi_weekly()["input"])
    on = constants_for(inputs.pay_date, "ON")
    resolved = fixture_runner.resolve_claims(inputs, on)
    assert resolved.td1.provincial.tc == on.provincial_bpa > 0
    assert resolved.td1.federal == inputs.td1.federal
    code0 = CalcInput.from_dict(
        {**bi_weekly()["input"], "td1": {"provincial": {"jurisdiction": "ON", "code": "0"}}}
    )
    assert fixture_runner.resolve_claims(code0, on).td1.provincial.tc == 0


def test_the_cra_fixture_set_runs_through_the_engine(editions: None) -> None:
    """The 40 CRA scenarios (N-04-T21): every one loads and calculates without error; none is
    compared yet (pending PDOC capture), so the default run passes and --strict fails."""
    out = runner()
    assert out.count("[not compared] pdoc_2026_") == 40
    assert "[ERROR]" not in out
    assert out.strip().endswith(
        "40 scenario(s): 0 passed, 0 failed, 0 error(s), 40 not compared (pending PDOC capture)."
    )
    with pytest.raises(CommandError, match="--strict: 40 scenario"):
        runner("--strict")
