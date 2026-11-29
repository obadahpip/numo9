"""E-06-T05 — CPA 005 validator CLI: the writer's files validate (fixtures and a generated batch
file); wrong lengths, wrong totals and counts, bad record order, record counts out of sequence,
another file's originator, non-numeric amounts, bad dates and blank payees are each detected;
``manage.py validate_cpa005`` exits 1 on a malformed file."""

from __future__ import annotations

from pathlib import Path

import pytest
from django.core.management import CommandError, call_command

from numo9.purchases.cpa005_validate import split_records, validate
from tests.cpa005_helpers import FIXTURES, seven_payments, two_payments


def fields(content: bytes) -> set[str]:
    return {p.field for p in validate(content)}


def edit(content: bytes, record: int, start: int, text: str) -> bytes:
    """Replace characters of ``record`` (1-based) from position ``start`` (1-based)."""
    rows = split_records(content)
    row = rows[record - 1].decode("ascii")
    rows[record - 1] = (row[: start - 1] + text + row[start - 1 + len(text) :]).encode("ascii")
    return b"".join(r + b"\r\n" for r in rows)


def test_writer_files_validate() -> None:
    assert validate(two_payments()) == []
    assert validate(seven_payments()) == []
    assert validate(two_payments().replace(b"\r\n", b"\n")) == []  # LF record ends
    assert validate(two_payments().replace(b"\r\n", b"")) == []  # one stream


def test_detects_wrong_lengths() -> None:
    rows = split_records(two_payments())
    short = b"".join(r + b"\r\n" for r in [rows[0], rows[1][:-1], rows[2]])
    problems = validate(short)
    assert [(p.record, p.field) for p in problems] == [(2, "record")]
    assert "1463 characters" in problems[0].message
    assert "record" in fields(two_payments() + b"X" * 10 + b"\r\n")


def test_detects_wrong_totals_and_counts() -> None:
    wrong_value = edit(two_payments(), 3, 47, "00000000135050")
    assert fields(wrong_value) == {"credit_value"}
    wrong_count = edit(two_payments(), 3, 61, "00000003")
    assert fields(wrong_count) == {"credit_count"}
    changed_amount = edit(two_payments(), 2, 25 + 3, "0000125051")  # first segment's amount
    assert fields(changed_amount) == {"credit_value"}
    assert "e_value" in fields(edit(two_payments(), 3, 69, "00000000000001"))


def test_detects_structure_problems() -> None:
    rows = split_records(two_payments())
    no_trailer = b"".join(r + b"\r\n" for r in rows[:2])
    assert {"record_type", "file"} <= fields(no_trailer)
    assert "record_count" in fields(edit(two_payments(), 2, 2, "000000005"))
    assert "originator_id" in fields(edit(two_payments(), 2, 11, "ZZ12345678"))
    assert "segment 1 amount" in fields(edit(two_payments(), 2, 28, "00000A2505"))
    assert "segment 1 due_date" in fields(edit(two_payments(), 2, 38, "026400"))
    assert "segment 1 payee_name" in fields(edit(two_payments(), 2, 25 + 80, " " * 30))
    assert "currency" in fields(edit(two_payments(), 1, 56, "EUR"))
    assert "record" in fields(two_payments().replace(b"Societe", "Société".encode()[:7]))


def test_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    call_command("validate_cpa005", str(FIXTURES / "two_payments.txt"))
    assert "OK " in capsys.readouterr().out
    bad = tmp_path / "bad.txt"
    bad.write_bytes(edit(two_payments(), 3, 47, "00000000000001"))
    with pytest.raises(CommandError, match="1 invalid"):
        call_command("validate_cpa005", str(bad), str(FIXTURES / "seven_payments.txt"))
    out = capsys.readouterr().out
    assert "INVALID" in out and "credit_value" in out
    with pytest.raises(CommandError):
        call_command("validate_cpa005", str(tmp_path / "missing.txt"))
