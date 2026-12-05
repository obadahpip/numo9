"""N-06-T07 — validator: re-parse a file, check totals, counts and lengths.

Acceptance: the files the builder writes validate (payroll golden file, 13-payee file, LF / no
separator, zero-filled unused segments, a debit file). Also each corruption is detected with
the record and field: lengths, non-ASCII, order, count gaps, another file's originator or
number, non-numeric and zero amounts, bad dates, blank account / payee, a used segment after an
unused one, wrong trailer totals and counts, corrections; and decode() returns every record's
named fields, segments with amounts and dates, and the totals.
"""

from __future__ import annotations

from dataclasses import replace

from numo9.eft import cpa005
from numo9.eft.validator import decode, split_records, validate
from tests.test_eft_cpa005 import CREATED, PAYROLL_THREE, SETTINGS, deposit, payroll_three


def fields(content: bytes) -> set[str]:
    return {p.field for p in validate(content)}


def edit(content: bytes, record: int, start: int, text: str) -> bytes:
    """Replace characters of ``record`` (1-based) from position ``start`` (1-based)."""
    rows = split_records(content)
    row = rows[record - 1].decode("ascii")
    rows[record - 1] = (row[: start - 1] + text + row[start - 1 + len(text) :]).encode("ascii")
    return b"".join(r + b"\r\n" for r in rows)


def thirteen() -> bytes:
    return cpa005.build_file(
        SETTINGS, 5, CREATED, [deposit(i, f"{i}.00", f"Employee {i}") for i in range(1, 14)]
    )


def test_built_files_validate() -> None:
    assert validate(payroll_three()) == []
    assert validate(thirteen()) == []
    assert validate(payroll_three().replace(b"\r\n", b"\n")) == []
    assert validate(payroll_three().replace(b"\r\n", b"")) == []
    zeros = cpa005.build_file(
        replace(SETTINGS, unused_segment_fill="zeros"), 1, CREATED, PAYROLL_THREE
    )
    assert validate(zeros) == []
    debit = cpa005.build_file(SETTINGS, 1, CREATED, [replace(PAYROLL_THREE[0], kind="D")])
    assert validate(debit) == []


def test_detects_wrong_lengths_and_characters() -> None:
    rows = split_records(payroll_three())
    short = b"".join(r + b"\r\n" for r in [rows[0], rows[1][:-1], rows[2]])
    problems = validate(short)
    assert [(p.record, p.field) for p in problems] == [(2, "record")]
    assert "1463 characters" in problems[0].message
    accented = payroll_three().replace(b"Maya Chen", "Maÿa Chen".encode()[:9])
    assert "record" in fields(accented)


def test_detects_order_and_count_problems() -> None:
    rows = split_records(payroll_three())
    assert {"record_type", "file"} <= fields(b"".join(r + b"\r\n" for r in rows[:2]))
    swapped = b"".join(r + b"\r\n" for r in [rows[1], rows[0], rows[2]])
    assert "record_type" in fields(swapped)
    assert "record_count" in fields(edit(payroll_three(), 2, 2, "000000007"))
    assert "originator_id" in fields(edit(payroll_three(), 3, 11, "ZZ00000000"))
    assert "file_creation_number" in fields(edit(payroll_three(), 2, 21, "0043"))
    assert "currency" in fields(edit(payroll_three(), 1, 56, "EUR"))
    assert "creation_date" in fields(edit(payroll_three(), 1, 25, "026367"))


def test_detects_segment_problems() -> None:
    content = payroll_three()
    assert "segment 1 amount" in fields(edit(content, 2, 28, "00000A4738"))
    assert {"segment 1 amount", "credit_value"} == fields(edit(content, 2, 28, "0000000000"))
    assert "segment 2 due_date" in fields(edit(content, 2, 265 + 13, "026000"))
    assert "segment 1 institution_id" in fields(edit(content, 2, 44, "100410001"))
    assert "segment 3 account" in fields(edit(content, 2, 505 + 28, " " * 12))
    assert "segment 1 payee_name" in fields(edit(content, 2, 25 + 80, " " * 30))
    gap = edit(content, 2, 265, " " * 240)  # segment 2 blank, segment 3 used
    assert "segment 3" in fields(gap)


def test_detects_wrong_totals() -> None:
    assert fields(edit(payroll_three(), 3, 47, "00000000653808")) == {"credit_value"}
    assert fields(edit(payroll_three(), 3, 61, "00000004")) == {"credit_count"}
    assert fields(edit(payroll_three(), 3, 25, "00000000000001")) == {"debit_value"}
    assert "f_count" in fields(edit(payroll_three(), 3, 105, "00000001"))
    changed = edit(payroll_three(), 2, 28, "0000204739")  # one cent more in segment 1
    assert fields(changed) == {"credit_value"}


def test_decode_shows_every_field() -> None:
    decoded = decode(payroll_three())
    assert decoded.valid and [r["type"] for r in decoded.records] == ["A", "C", "Z"]
    header = decoded.records[0]
    assert header["creation_date"] == "2026-12-09"
    shown = {f["name"]: f["value"] for f in header["fields"]}
    assert shown["originator_id"] == "MPS0012345" and shown["data_centre"] == "00310"
    assert {f["name"] for f in header["fields"]} >= {"currency", "file_creation_number"}
    segments = decoded.records[1]["segments"]
    assert [s["amount_cents"] for s in segments] == [204738, 299069, 150000]
    assert segments[0]["due_date"] == "2026-12-11"
    payee = next(f for f in segments[1]["fields"] if f["name"] == "payee_name")
    assert payee["value"].strip() == "Omar Haddad" and (payee["start"], payee["end"]) == (
        265 + 80,
        265 + 109,
    )
    assert decoded.totals == {
        "credit_value": 653807,
        "credit_count": 3,
        "debit_value": 0,
        "debit_count": 0,
        "records": 3,
    }
    assert decode(edit(payroll_three(), 3, 61, "00000004")).as_dict()["valid"] is False
