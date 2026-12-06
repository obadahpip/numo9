"""P-06-T06 — program-account validator (BN Luhn check digit, program identifiers as data,
reference number). Acceptance: an invalid BN is rejected with a message (fixtures)."""

from __future__ import annotations

import datetime as dt

import pytest
from django.core.exceptions import ValidationError

from numo9.taxproviders.program_accounts import (
    is_valid,
    parse,
    programs,
    programs_for,
    remittance_reference,
)

VALID = [
    ("123456782RT0001", "RT", "cra", "123456782 RT 0001"),
    ("123456782 rp 0002", "RP", "cra", "123456782 RP 0002"),
    ("123-456-782-RC-0001", "RC", "cra", "123456782 RC 0001"),
    ("1234567890TQ0001", "TQ", "rq", "1234567890 TQ 0001"),
    ("1006001234 RS 0001", "RS", "rq", "1006001234 RS 0001"),
]


@pytest.mark.parametrize(("value", "program", "agency", "display"), VALID)
def test_valid_accounts(value: str, program: str, agency: str, display: str) -> None:
    account = parse(value)
    assert (account.program, account.agency, account.display) == (program, agency, display)
    assert is_valid(value)


@pytest.mark.parametrize(
    ("value", "code", "words"),
    [
        ("", "taxproviders.account.required", "Enter the program account"),
        ("123456789RT0001", "taxproviders.account.bn_check_digit", "isn't a valid Business"),
        ("000000000RT0001", "taxproviders.account.bn_check_digit", "000000000"),
        ("123456782RT0000", "taxproviders.account.reference", "starts at 0001"),
        ("123456782XX0001", "taxproviders.account.format", "looks like 123456782 RT 0001"),
        ("12345678RT0001", "taxproviders.account.format", "isn't a program account"),
        ("123456782", "taxproviders.account.format", "isn't a program account"),
    ],
)
def test_invalid_accounts_are_rejected_with_a_message(value: str, code: str, words: str) -> None:
    with pytest.raises(ValidationError) as error:
        parse(value)
    assert error.value.code == code
    assert words in error.value.messages[0]
    assert not is_valid(value)


def test_wrong_program_for_the_obligation() -> None:
    assert parse("123456782RT0001", obligation="gst_hst").program == "RT"
    with pytest.raises(ValidationError) as error:
        parse("123456782RP0001", obligation="gst_hst")
    assert error.value.code == "taxproviders.account.program"
    assert "RP account" in error.value.messages[0] and "RT" in error.value.messages[0]
    assert programs_for("payroll_remittance") == ["RP", "RS"]
    assert parse("123456782RC0001", programs_allowed=["RC"]).program == "RC"


def test_programs_are_data_and_reference_format() -> None:
    assert set(programs()) == {"RT", "RP", "RC", "TQ", "RS"}
    assert programs()["RT"].obligations == ("gst_hst",)
    account = parse("123456782 RT 0001")
    assert remittance_reference(account, dt.date(2026, 9, 30)) == "123456782RT0001 20260930"
    assert remittance_reference("123456782 RC 0001", None) == "123456782RC0001"
