"""N-06-T03 — CPA 005 record builders: A / C / Z with fixed-width padding, Julian dates, cents.

Acceptance: byte-exact against reference samples (golden files) —
``tests/fixtures/eft/payroll_three.txt`` (three payroll deposits, transaction code 200) and the
E-06 fixture ``tests/fixtures/cpa005/two_payments.txt``, written by the E-06 writer before the
shared builder existed. Also: every field where docs/payments/cpa005.md puts it, Julian dates
across years, cents and the 10-digit limit, numeric fields refused when not digits or too long,
the record separator variants and the zero-filled unused segments.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path

import pytest

from numo9.eft import cpa005
from numo9.eft.cpa005 import BuildError, Payment, Settings
from numo9.eft.layout import FIELDS, RECORD, SEGMENT, SEGMENT_FIELDS

EFT_FIXTURES = Path(__file__).parent / "fixtures" / "eft"
E06_FIXTURES = Path(__file__).parent / "fixtures" / "cpa005"

#: The payroll originator of the golden file (values made up).
SETTINGS = Settings(
    originator_id="MPS0012345",
    data_centre="00310",
    short_name="MAPLE PINE",
    long_name="Maple & Pine Supply Co.",
    return_institution="003",
    return_transit="01234",
    return_account="5550001",
)
PAY_DATE = dt.date(2026, 12, 11)
CREATED = dt.date(2026, 12, 9)


def deposit(n: int, amount: str, name: str) -> Payment:
    return Payment(
        amount=Decimal(amount),
        due_date=PAY_DATE,
        institution="004",
        transit=f"{10000 + n:05d}",
        account=f"98765{n:02d}",
        payee_name=name,
        cross_reference=f"2026-25-E{n:04d}",
        sundry="PAY 20261211",
    )


PAYROLL_THREE = [
    deposit(1, "2047.38", "Maya Chen"),
    deposit(2, "2990.69", "Omar Haddad"),
    deposit(3, "1500.00", "Dana Lee"),
]


def payroll_three() -> bytes:
    return cpa005.build_file(SETTINGS, 42, CREATED, PAYROLL_THREE)


def lines(content: bytes) -> list[str]:
    assert content.endswith(b"\r\n")
    return content.decode("ascii").split("\r\n")[:-1]


def test_golden_payroll_file_byte_for_byte() -> None:
    assert payroll_three() == (EFT_FIXTURES / "payroll_three.txt").read_bytes()


def test_golden_e06_sample_byte_for_byte() -> None:
    """The file the E-06 writer produced (tests/fixtures/cpa005), rebuilt by the shared builder."""
    e06 = Settings(
        originator_id="AB12345678",
        data_centre="00310",
        short_name="REFINED INT",
        long_name="Refined Interiors Inc.",
        return_institution="003",
        return_transit="12345",
        return_account="1234567",
        transaction_code="450",
    )

    def credit(n: int, amount: str, name: str) -> Payment:
        return Payment(
            amount=Decimal(amount),
            due_date=dt.date(2026, 6, 25),
            institution="004",
            transit="54321",
            account=f"00012345{n:04d}",
            payee_name=name,
            cross_reference=f"0007-C{n:04d}",
            sundry=f"BILL-{n:04d}",
        )

    built = cpa005.build_file(
        e06,
        7,
        dt.date(2026, 6, 24),
        [credit(1, "1250.50", "Société Bois Nord"), credit(2, "99.99", "Maple Supply Co.")],
    )
    assert built == (E06_FIXTURES / "two_payments.txt").read_bytes()


def test_header_record_fields() -> None:
    a = lines(payroll_three())[0]
    assert len(a) == RECORD
    assert (a[0], a[1:10], a[10:20], a[20:24]) == ("A", "000000001", "MPS0012345", "0042")
    assert a[24:30] == "026343"  # 9 Dec 2026 is day 343
    assert (a[30:35], a[35:55], a[55:58]) == ("00310", " " * 20, "CAD")
    assert a[58:] == " " * (RECORD - 58)


def test_detail_record_fields() -> None:
    c = lines(payroll_three())[1]
    assert (c[0], c[1:10], c[10:20], c[20:24]) == ("C", "000000002", "MPS0012345", "0042")
    seg = c[24 : 24 + SEGMENT]
    values = {name: seg[start - 1 : end] for name, start, end, _k in SEGMENT_FIELDS}
    assert values == {
        "transaction_type": "200",
        "amount": "0000204738",
        "due_date": "026345",
        "institution_id": "000410001",
        "account": "9876501     ",
        "trace_number": "0" * 22,
        "stored_transaction_type": "000",
        "short_name": "MAPLE PINE     ",
        "payee_name": "Maya Chen".ljust(30),
        "long_name": "Maple & Pine Supply Co.".ljust(30),
        "user_id": "MPS0012345",
        "cross_reference": "2026-25-E0001".ljust(19),
        "return_institution_id": "000301234",
        "return_account": "5550001     ",
        "sundry": "PAY 20261211   ",
        "filler": " " * 22,
        "settlement_code": "  ",
        "invalid_data_element": "0" * 11,
    }
    assert c[264:277] == "2000000299069" and c[504:517] == "2000000150000"
    assert c[744:] == " " * (RECORD - 744)  # segments 4–6 unused: blank


def test_trailer_record_fields() -> None:
    z = lines(payroll_three())[2]
    values = {name: z[start - 1 : end] for name, start, end, _k in FIELDS["Z"]}
    assert values["record_type"] == "Z" and values["record_count"] == "000000003"
    assert (values["debit_value"], values["debit_count"]) == ("0" * 14, "0" * 8)
    assert values["credit_value"] == "00000000653807"  # 2047.38 + 2990.69 + 1500.00
    assert values["credit_count"] == "00000003"
    assert values["e_value"] + values["e_count"] + values["f_value"] + values["f_count"] == "0" * 44
    assert values["filler"] == " " * (RECORD - 112)


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (dt.date(2026, 1, 1), "026001"),
        (dt.date(2026, 12, 11), "026345"),
        (dt.date(2026, 12, 31), "026365"),
        (dt.date(2028, 12, 31), "028366"),  # leap year
        (dt.date(2030, 2, 1), "030032"),
    ],
)
def test_julian_dates(day: dt.date, expected: str) -> None:
    assert cpa005.julian(day) == expected


@pytest.mark.parametrize(
    ("amount", "expected"),
    [("0.01", 1), ("2047.38", 204738), ("2047.385", 204739), ("99999999.99", 9999999999)],
)
def test_cents(amount: str, expected: int) -> None:
    assert cpa005.cents(Decimal(amount)) == expected


@pytest.mark.parametrize("amount", ["0", "-5.00", "100000000.00"])
def test_amount_out_of_range_refused(amount: str) -> None:
    with pytest.raises(BuildError) as caught:
        cpa005.cents(Decimal(amount))
    assert caught.value.code == "eft.amount.range" and caught.value.field == "amount"


def test_numeric_padding_and_refusals() -> None:
    assert cpa005.numeric(42, 5) == "00042" and cpa005.numeric("00310", 5) == "00310"
    with pytest.raises(BuildError) as caught:
        cpa005.numeric("12A", 5, "data_centre")
    assert caught.value.code == "eft.field.numeric" and caught.value.field == "data_centre"
    with pytest.raises(BuildError) as caught:
        cpa005.numeric(10000, 4, "file_creation_number")
    assert caught.value.code == "eft.field.too_long"


def test_alpha_padding_cuts_to_width() -> None:
    assert cpa005.alpha("ACME", 10) == "ACME      "
    assert cpa005.alpha("A very long payee name that keeps going", 30) == (
        "A very long payee name that ke"
    )
    assert cpa005.alpha("Maya Chen", 12, upper=True) == "MAYA CHEN   "


def test_record_separators() -> None:
    from dataclasses import replace

    lf = cpa005.build_file(replace(SETTINGS, record_separator="lf"), 42, CREATED, PAYROLL_THREE)
    none = cpa005.build_file(replace(SETTINGS, record_separator="none"), 42, CREATED, PAYROLL_THREE)
    assert lf == payroll_three().replace(b"\r\n", b"\n")
    assert none == payroll_three().replace(b"\r\n", b"") and len(none) == 3 * RECORD
    with pytest.raises(BuildError):
        cpa005.build_file(replace(SETTINGS, record_separator="cr"), 42, CREATED, PAYROLL_THREE)


def test_unused_segments_zero_filled_variant() -> None:
    from dataclasses import replace

    c = lines(
        cpa005.build_file(
            replace(SETTINGS, unused_segment_fill="zeros"), 42, CREATED, PAYROLL_THREE
        )
    )[1]
    unused = c[744 : 744 + SEGMENT]
    assert unused == cpa005.blank_segment("zeros")
    assert unused[0:28] == "0" * 28 and unused[28:40] == " " * 12
    assert unused[229:240] == "0" * 11


def test_payment_transaction_code_overrides_the_originator() -> None:
    from dataclasses import replace

    one = replace(PAYROLL_THREE[0], transaction_code="450")
    c = lines(cpa005.build_file(SETTINGS, 1, CREATED, [one]))[1]
    assert c[24:27] == "450"


def test_debit_records_count_in_the_trailer() -> None:
    from dataclasses import replace

    debit = replace(PAYROLL_THREE[0], kind="D")
    a, d, z = lines(cpa005.build_file(SETTINGS, 1, CREATED, [debit]))
    assert d[0] == "D" and z[24:38] == "00000000204738" and z[38:46] == "00000001"
    assert z[46:68] == "0" * 22
    with pytest.raises(BuildError) as caught:
        cpa005.detail_record(SETTINGS, 2, 1, [debit, PAYROLL_THREE[1]])
    assert caught.value.code == "eft.record.kind"


def test_empty_file_refused() -> None:
    with pytest.raises(BuildError) as caught:
        cpa005.build_file(SETTINGS, 1, CREATED, [])
    assert caught.value.code == "eft.file.empty"
