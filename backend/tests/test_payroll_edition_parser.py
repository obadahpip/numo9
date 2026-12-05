"""N-12-T04 — edition files (XLSX / CSV / JSON) → typed rows with row-level errors.

Acceptance: a malformed file gives an error list with sheet / row / field. Also: the three
formats of the same edition parse to the same document; decimals never go through float; the
payload round-trips.
"""

from __future__ import annotations

import copy
import json
from decimal import Decimal
from typing import Any

import pytest

from numo9.payroll.parser import RowError, parse_edition, payload_to_document
from tests.payroll_helpers import payload_bytes, payload_csv, payload_xlsx, sample_payload


def errors_of(data: bytes, filename: str) -> list[RowError]:
    result = parse_edition(data, filename)
    assert result.document is None
    return result.errors


@pytest.mark.parametrize(
    ("encode", "filename", "fmt"),
    [
        (payload_bytes, "edition.json", "json"),
        (payload_xlsx, "edition.xlsx", "xlsx"),
        (payload_csv, "edition.csv", "csv"),
    ],
)
def test_every_format_parses_the_same_document(encode: Any, filename: str, fmt: str) -> None:
    payload = sample_payload()
    result = parse_edition(encode(payload), filename)
    assert result.errors == []
    assert result.ok and result.format == fmt
    doc = result.document
    assert doc is not None
    assert doc.metadata.tax_year == 2026
    assert doc.metadata.effective_from.isoformat() == "2026-01-01"
    assert len(doc.federal) == 5
    assert doc.federal[0].rate == Decimal("0.14")
    assert doc.federal[-1].upper is None
    assert len(doc.provinces) == 26
    cpp = {r.code: r.value for r in doc.statutory if r.plan == "CPP"}
    assert cpp["max_contribution"] == Decimal("4230.45")
    reference = parse_edition(payload_bytes(payload), "edition.json").document
    assert reference is not None
    assert doc.to_payload() == reference.to_payload()


def test_payload_round_trip() -> None:
    doc = parse_edition(payload_bytes(sample_payload()), "e.json").document
    assert doc is not None
    stored = json.loads(json.dumps(doc.to_payload()))
    assert payload_to_document(stored).to_payload() == doc.to_payload()


def test_json_numbers_are_read_as_decimals() -> None:
    payload = sample_payload()
    text = payload_bytes(payload).decode().replace('"0.0595"', "0.0595")
    doc = parse_edition(text.encode(), "e.json").document
    assert doc is not None
    rate = next(r.value for r in doc.statutory if r.plan == "CPP" and r.code == "rate")
    assert rate == Decimal("0.0595") and str(rate) == "0.0595"


def test_malformed_xlsx_reports_sheet_row_and_field() -> None:
    payload = sample_payload()
    payload["federal"][1]["rate"] = "20.5"  # a percentage instead of a fraction
    payload["federal"][2]["lower"] = "117,045"  # thousands separator
    payload["statutory"][0]["plan"] = "PPC"
    payload["provinces"][0]["jurisdiction"] = "XX"
    payload["misc"][0]["value"] = "abc"
    errors = errors_of(payload_xlsx(payload), "edition.xlsx")
    found = {(e.sheet, e.row, e.field, e.code) for e in errors}
    assert ("federal", 3, "rate", "payroll.parse.rate") in found  # header row 1, rows from 2
    assert ("federal", 4, "lower", "payroll.parse.separator") in found
    assert ("statutory", 2, "plan", "payroll.parse.choice") in found
    assert ("provinces", 2, "jurisdiction", "payroll.parse.choice") in found
    assert ("misc", 2, "value", "payroll.parse.number") in found
    assert all(e.message for e in errors)


def test_malformed_json_reports_item_numbers() -> None:
    payload = sample_payload()
    payload["claim_codes"][1]["code"] = "1.5"
    payload["federal"][0]["constant"] = "-1"
    payload["provincial_constants"][3]["code"] = "BPA!"
    del payload["federal"][4]["rate"]
    found = {(e.sheet, e.row, e.field, e.code) for e in errors_of(payload_bytes(payload), "e.json")}
    assert ("claim_codes", 2, "code", "payroll.parse.integer") in found
    assert ("federal", 1, "constant", "payroll.parse.negative") in found
    assert ("provincial_constants", 4, "code", "payroll.parse.code") in found
    assert ("federal", 5, "rate", "payroll.parse.required") in found


def test_too_many_decimals() -> None:
    payload = sample_payload()
    payload["federal"][0]["lower"] = "0.001"
    payload["statutory"][0]["value"] = "0.05951234"
    codes = {(e.sheet, e.code) for e in errors_of(payload_bytes(payload), "e.json")}
    assert ("federal", "payroll.parse.places") in codes
    assert ("statutory", "payroll.parse.places") in codes


def test_metadata_problems() -> None:
    payload = sample_payload()
    payload["metadata"]["effective_from"] = "01/07/2026"
    del payload["metadata"]["confirmation"]
    payload["metadata"]["colour"] = "blue"
    found = {(e.sheet, e.field, e.code) for e in errors_of(payload_xlsx(payload), "e.xlsx")}
    assert ("metadata", "effective_from", "payroll.parse.date") in found
    assert ("metadata", "confirmation", "payroll.parse.required") in found
    assert ("metadata", "colour", "payroll.parse.unknown_key") in found


def test_missing_sheet_unknown_sheet_and_unknown_column() -> None:
    payload = sample_payload()
    del payload["statutory"]
    payload["extras"] = []
    payload["misc"][0]["colour"] = "x"
    found = {(e.sheet, e.field, e.code) for e in errors_of(payload_bytes(payload), "e.json")}
    assert ("statutory", "", "payroll.parse.missing_sheet") in found
    assert ("", "extras", "payroll.parse.unknown_sheet") in found
    assert ("misc", "colour", "payroll.parse.unknown_column") in found


def test_claim_codes_sheet_is_optional() -> None:
    payload = sample_payload()
    del payload["claim_codes"]
    result = parse_edition(payload_bytes(payload), "e.json")
    assert result.ok


def test_csv_needs_the_sheet_column_and_known_sheets() -> None:
    errors = errors_of(b"key,value\ntax_year,2026\n", "e.csv")
    assert errors[0].code == "payroll.parse.csv_sheet_column"
    data = payload_csv(sample_payload()).decode() + "nonsense,,,,,,,,,,,,,\n"
    found = {e.code for e in errors_of(data.encode(), "e.csv")}
    assert "payroll.parse.unknown_sheet" in found


def test_unreadable_files() -> None:
    assert errors_of(b"{not json", "e.json")[0].code == "payroll.parse.json"
    assert errors_of(b"[1, 2]", "e.json")[0].code == "payroll.parse.json"
    assert errors_of(b"", "e.csv")[0].code == "imports.file.empty"
    assert errors_of(b"PK\x03\x04garbage", "e.xlsx")[0].sheet == ""


def test_wrong_template_version() -> None:
    payload = copy.deepcopy(sample_payload())
    payload["template_version"] = "9"
    found = {e.code for e in errors_of(payload_bytes(payload), "e.json")}
    assert "payroll.parse.version" in found
