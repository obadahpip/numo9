"""N-09-T01 — ROE block requirements and reason codes documented as data.

Acceptance: documented (docs/payroll/roe.md). The seed file the ROE model reads
(numo9/roe/data/roe_reference.json) must say the same as the page: every reason code of the page's
table is in the data and nothing else, the pay-period lookback counts match, the block 17A / 17C /
19 codes match; codes are well formed, recall is refused for reasons E, G and M, every row has an
English and a French name.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs" / "payroll" / "roe.md"
DATA = ROOT / "backend" / "numo9" / "roe" / "data" / "roe_reference.json"


def data() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(DATA.read_text(encoding="utf-8"))
    return loaded


def section(title: str) -> str:
    text = DOC.read_text(encoding="utf-8")
    start = text.index(f"## {title}")
    end = text.find("\n## ", start + 1)
    return text[start : end if end != -1 else None]


def first_cells(markdown: str) -> list[list[str]]:
    rows = []
    for line in markdown.splitlines():
        if line.startswith("|") and not line.startswith("|---"):
            rows.append([cell.strip().strip("`") for cell in line.strip("|").split("|")])
    return rows[1:]  # without the header


def test_reason_codes_match_the_page() -> None:
    page = {row[0] for row in first_cells(section("Reason codes (block 16)"))}
    codes = [row["code"] for row in data()["reason_codes"]]
    assert len(codes) == len(set(codes))
    assert set(codes) == page
    assert {"A00", "E00", "M00", "K00", "Z00"} <= page


def test_reason_codes_are_well_formed() -> None:
    for row in data()["reason_codes"]:
        assert re.fullmatch(r"[A-Z]\d\d", row["code"]), row
        assert row["group"] == row["code"][0]
        assert row["group"] not in set("CILOQRSTUVWXY")
        assert row["name_en"] and row["name_fr"]
        if row["code"] != "P00":  # "Parental" is the same word in both languages
            assert row["name_en"] != row["name_fr"], row
        assert row["recall_allowed"] is (row["group"] not in {"E", "G", "M"})
    assert [r["code"] for r in data()["reason_codes"] if r["needs_comment"]] == ["K00"]


def test_pay_period_lookback_matches_the_page() -> None:
    page = {
        row[0]: (int(row[2]), int(row[3]), int(row[4]))
        for row in first_cells(section("Pay-period types and the lookback"))
        if len(row) == 5 and row[2].isdigit()
    }
    rules = {
        r["code"]: (r["hours_periods"], r["earnings_periods"], r["total_earnings_periods"])
        for r in data()["pay_period_rules"]
    }
    assert rules == page
    assert rules["B"] == (27, 27, 14)
    assert rules["W"] == (53, 53, 27)
    periods = {r["code"]: r["periods_per_year"] for r in data()["pay_period_rules"]}
    assert periods == {"W": 52, "B": 26, "S": 24, "E": 24, "M": 12, "O": 12, "H": 13}


def test_money_codes_match_the_page() -> None:
    by_block: dict[str, set[str]] = {}
    for row in data()["money_codes"]:
        by_block.setdefault(row["block"], set()).add(row["code"])
        assert row["name_en"] and row["name_fr"]
    assert by_block["17A"] == {
        row[0] for row in first_cells(section("Block 17A — vacation pay codes"))
    }
    assert by_block["19"] == {
        row[0] for row in first_cells(section("Block 19 — special payments codes"))
    }
    page_17c = {row[0] for row in first_cells(section("Block 17C — other monies codes"))}
    expanded = set()
    for code in page_17c:
        if "–" in code:  # a range such as B05–B11
            first, last = code.split("–")
            prefix = first[0]
            expanded |= {f"{prefix}{n:02d}" for n in range(int(first[1:]), int(last[1:]) + 1)}
        else:
            expanded.add(code)
    assert by_block["17C"] == expanded


def test_uncertain_rows_are_flagged_and_rules_recorded() -> None:
    loaded = data()
    flagged = [r["code"] for r in loaded["reason_codes"] if r["note"]]
    assert "G07" in flagged
    assert all(
        "confirm with Service Canada ROE Web guide" in r["note"]
        for r in loaded["money_codes"]
        if r["note"]
    )
    assert [r["code"] for r in loaded["recall_codes"]] == ["U", "N", "Y"]
    assert loaded["due_days_after_period_end"] == 5 and loaded["interruption_days"] == 7
    text = DOC.read_text(encoding="utf-8")
    assert text.count("confirm with Service Canada ROE Web guide") >= 10
    blocks = [*map(str, range(1, 15)), "15A", "15B", "15C", "16", "17A", "17B", "17C"]
    for block in [*blocks, *map(str, range(18, 23))]:
        assert re.search(rf"^\| {block} \|", section("Blocks"), re.M), f"block {block}"
