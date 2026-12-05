"""N-06-T04 — segmentation: six payments (segments of 240) per detail record.

Acceptance: 13 payees → 3 C records (6 + 6 + 1). Also: exactly 6 and 7 payees, record counts
from 000000001 without gaps and the trailer counting every record, the E-06 seven-payment
reference file rebuilt byte for byte, unused segments only at the end of the last record,
credits before debits, and a total too large for the trailer refused.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from numo9.eft import cpa005
from numo9.eft.cpa005 import BuildError, Payment, Settings
from numo9.eft.layout import RECORD, SEGMENT, segment_offset
from tests.test_eft_cpa005 import CREATED, SETTINGS, deposit

E06_FIXTURES = Path(__file__).parent / "fixtures" / "cpa005"


def payees(n: int) -> list[Payment]:
    return [deposit(i, f"{100 + i}.25", f"Employee {i:02d}") for i in range(1, n + 1)]


def records_of(n: int) -> list[str]:
    return cpa005.build_file(SETTINGS, 9, CREATED, payees(n)).decode("ascii").split("\r\n")[:-1]


def used_segments(record: str) -> int:
    return sum(
        1 for i in range(6) if record[segment_offset(i) : segment_offset(i) + SEGMENT].strip()
    )


def test_thirteen_payees_make_three_c_records() -> None:
    rows = records_of(13)
    assert [r[0] for r in rows] == ["A", "C", "C", "C", "Z"]
    assert [used_segments(r) for r in rows[1:4]] == [6, 6, 1]
    assert [r[1:10] for r in rows] == [f"{n:09d}" for n in range(1, 6)]
    assert {len(r) for r in rows} == {RECORD}
    z = rows[-1]
    assert int(z[60:68]) == 13 and int(z[46:60]) == sum(10025 + 100 * i for i in range(1, 14))
    # Payees in order: the 7th payee opens the second record, the 13th the third.
    assert rows[2][24 + 80 : 24 + 110].strip() == "Employee 07"
    assert rows[3][24 + 80 : 24 + 110].strip() == "Employee 13"
    assert rows[3][264:] == " " * (RECORD - 264)


@pytest.mark.parametrize(("n", "shape"), [(1, [1]), (6, [6]), (7, [6, 1]), (12, [6, 6])])
def test_record_shapes(n: int, shape: list[int]) -> None:
    rows = records_of(n)
    assert [used_segments(r) for r in rows[1:-1]] == shape
    assert rows[-1][1:10] == f"{len(rows):09d}"


def test_e06_seven_payment_reference_file() -> None:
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
    credits = [
        Payment(
            amount=Decimal(f"{n}00.00"),
            due_date=dt.date(2026, 6, 25),
            institution="004",
            transit="54321",
            account=f"00012345{n:04d}",
            payee_name=f"Supplier {n}",
            cross_reference=f"0007-C{n:04d}",
            sundry=f"BILL-{n:04d}",
        )
        for n in range(1, 8)
    ]
    built = cpa005.build_file(e06, 7, dt.date(2026, 6, 24), credits)
    assert built == (E06_FIXTURES / "seven_payments.txt").read_bytes()


def test_credits_before_debits_each_in_their_own_records() -> None:
    mixed = [*payees(2), replace(deposit(3, "10.00", "Debit one"), kind="D"), *payees(1)]
    groups = cpa005.chunks(mixed)
    assert [[p.kind for p in g] for g in groups] == [["C", "C", "C"], ["D"]]
    rows = cpa005.records(SETTINGS, 1, CREATED, mixed)
    assert [r[0] for r in rows] == ["A", "C", "D", "Z"]


def test_unknown_kind_refused() -> None:
    with pytest.raises(BuildError) as caught:
        cpa005.chunks([replace(deposit(1, "1.00", "X"), kind="E")])
    assert caught.value.code == "eft.record.kind"


def test_trailer_total_too_large_refused() -> None:
    big = [deposit(i, "99999999.99", f"Employee {i}") for i in range(10_001)]
    with pytest.raises(BuildError) as caught:
        cpa005.build_file(SETTINGS, 1, CREATED, big)
    assert caught.value.code == "eft.field.too_long" and caught.value.field == "credit_value"
