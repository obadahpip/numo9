"""CPA 005 fixtures for the E-06-T04/T05 tests: a fixed header and payments, the files built from
them (``tests/fixtures/cpa005/*.txt``)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path

from numo9.purchases.cpa005 import Credit, Header, build

FIXTURES = Path(__file__).parent / "fixtures" / "cpa005"

HEADER = Header(
    originator_id="AB12345678",
    file_creation_number=7,
    creation_date=dt.date(2026, 6, 24),
    data_centre="00310",
    short_name="REFINED INT",
    long_name="Refined Interiors Inc.",
    return_institution="003",
    return_transit="12345",
    return_account="1234567",
)


def credit(n: int, amount: str = "1250.50", name: str = "Société Bois Nord") -> Credit:
    return Credit(
        amount=Decimal(amount),
        due_date=dt.date(2026, 6, 25),
        institution="004",
        transit="54321",
        account=f"00012345{n:04d}",
        payee_name=name,
        cross_reference=f"0007-C{n:04d}",
        sundry=f"BILL-{n:04d}",
    )


def two_payments() -> bytes:
    return build(HEADER, [credit(1), credit(2, "99.99", "Maple Supply Co.")])


def seven_payments() -> bytes:
    return build(HEADER, [credit(n, f"{n}00.00", f"Supplier {n}") for n in range(1, 8)])
