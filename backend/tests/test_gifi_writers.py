"""G-07-T07 — export writers: CSV and the GIFI flat file (integration with the format validator
that stands in for the T2 software import).

Acceptance: the sample flat file passes the validator (records, order, required totals, sums,
2599 = 3640); tampered files are refused with the reason; the CSV holds every line with cents and
the Schedule 141 answers.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
from typing import Any

import pytest

from numo9.tax.gifi_export import build
from numo9.tax.gifi_writers import filename, render_csv, render_gfi, validate_gfi
from numo9.tax.schedule141 import block

from .gifi_helpers import t2_year
from .period_close_helpers import close_books

pytestmark = pytest.mark.django_db

YEAR_END = dt.date(2026, 12, 31)


@pytest.fixture
def sample() -> dict[str, Any]:
    books = close_books()
    t2_year(books["org"])
    exact = build(books["org"], YEAR_END)
    dollars = build(books["org"], YEAR_END, whole_dollars=True)
    return {
        "exact": exact,
        "gfi": render_gfi(dollars),
        "csv": render_csv(exact, block(books["org"], YEAR_END)),
        "name": filename(dollars, "gfi"),
    }


def test_flat_file_passes_the_validator(sample: dict[str, Any]) -> None:
    content: bytes = sample["gfi"]
    assert validate_gfi(content) == []
    text = content.decode("ascii")
    assert text.endswith("\r\n") and "\n" not in text.replace("\r\n", "")
    records = text.split("\r\n")[:-1]
    assert records[0] == "1002,111800"
    for record in ("1063,-500", "1901,-3000", "2599,128300", "3640,128300", "3600,49800"):
        assert record in records, record
    assert records.index("3640,128300") < records.index("8000,80001")  # Schedule 100 first
    assert all(not r.endswith(",0") for r in records)  # zero items left out (no zero totals here)
    assert records[-1] == "9999,29801"
    assert sample["name"] == "gifi-refined-interiors-inc-20261231.gfi"


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (
            lambda t: t.replace("1002,111800", "1002,111801"),
            "2599 is 128300 but the records add up to 128301",
        ),
        (lambda t: t.replace("1002,111800", "1002,111800.00"), "is not CODE,AMOUNT"),
        (lambda t: t.replace("1002,111800", "1234,111800"), "1234 is not a GIFI code"),
        (lambda t: t.replace("2599,128300\r\n", ""), "required total 2599 is missing"),
        (lambda t: "8000,1\r\n" + t, "out of order"),
        (lambda t: t + "9999,29801\r\n", "appears twice"),
        (lambda t: t.rstrip("\r\n"), "no CRLF"),
    ],
)
def test_validator_refuses_tampered_files(
    sample: dict[str, Any], change: Any, problem: str
) -> None:
    tampered = change(sample["gfi"].decode("ascii")).encode("ascii")
    problems = validate_gfi(tampered)
    assert any(problem in item for item in problems), problems


def test_flat_file_needs_whole_dollars(sample: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        render_gfi(sample["exact"])


def test_csv(sample: dict[str, Any]) -> None:
    content: bytes = sample["csv"]
    assert content.startswith("﻿".encode())
    table = list(csv.reader(io.StringIO(content.decode("utf-8-sig"))))
    assert table[0] == ["schedule", "code", "description", "amount", "total"]
    lines = {row[1]: row for row in table[1:] if row[0] in ("100", "125")}
    assert lines["1002"] == [
        "100",
        "1002",
        "Deposits in Canadian banks and institutions – Canadian currency",
        "111800.25",
        "0",
    ]
    assert lines["2599"][3:] == ["128300.25", "1"] and lines["9999"][3:] == ["29800.26", "1"]
    assert len(lines) == len(sample["exact"].lines)
    schedule141 = [row for row in table if row[0] == "141"]
    assert len(schedule141) == 13
    assert schedule141[4][:2] == ["141", "engagement_type"]
