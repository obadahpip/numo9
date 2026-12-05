"""M-04-T05 — claim-code resolver: the total claim amount → the claim code of the edition's
claim-code table (N-12 ``ClaimCode`` rows, read through N-01).

Acceptance: an amount maps to the correct code per edition. Also: 0 → code 0, exact upper bound
→ that code, a cent above → the next, above the last closed range → "X" with the amount itself,
an open last range → that code, exempt → "E", a jurisdiction without a table (Quebec's
TP-1015.3) → the amount itself; the July edition's table is used from 1 July; the code is stored
on the claim with the edition it came from, blank when no edition covers the year.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.core.cache import cache

from numo9.accounts.models import User
from numo9.payroll.activation import activate_edition
from numo9.payroll.constants import ClaimCodeRange
from numo9.payroll.constants import clear_cache as clear_constants
from numo9.payroll.editions import upload_edition
from numo9.payroll.models import PayrollEdition
from numo9.people import td1
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_helpers import payload_bytes, sample_payload
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db
D = dt.date
M = Decimal

#: A synthetic federal table: code 0 (nil), 1 up to 16,452, then 2 … 10 in steps of 3,000.
STEP = 3000


def federal_table(
    bpa: int = 16452, step: int = STEP, *, open_last: bool = False
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = [
        {"jurisdiction": "FED", "code": 0, "claim_from": "0", "claim_to": "0", "tc": "0"},
        {"jurisdiction": "FED", "code": 1, "claim_from": "0", "claim_to": str(bpa), "tc": str(bpa)},
    ]
    low = M(bpa)
    for code in range(2, 11):
        high = low + step
        rows.append(
            {
                "jurisdiction": "FED",
                "code": code,
                "claim_from": str(low + M("0.01")),
                "claim_to": None if open_last and code == 10 else str(high),
                "tc": str(((low + high) / 2).quantize(M("0.01"))),
            }
        )
        low = high
    return rows


def ontario_table() -> list[dict[str, Any]]:
    return [
        {"jurisdiction": "ON", "code": 0, "claim_from": "0", "claim_to": "0", "tc": "0"},
        {"jurisdiction": "ON", "code": 1, "claim_from": "0", "claim_to": "12989", "tc": "12989"},
        {
            "jurisdiction": "ON",
            "code": 2,
            "claim_from": "12989.01",
            "claim_to": "15000",
            "tc": "13994.50",
        },
    ]


def load(effective_from: str = "2026-01-01", **table: Any) -> PayrollEdition:
    payload = sample_payload(effective_from=effective_from)
    payload["claim_codes"] = federal_table(**table) + ontario_table()
    edition = upload_edition(payload_bytes(payload), f"e-{effective_from}.json").edition
    assert edition is not None
    return activate_edition(edition)


@pytest.fixture(autouse=True)
def _fresh() -> None:
    cache.clear()
    clear_constants()
    td1.clear_cache()


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def dana() -> User:
    return User.objects.create_user(email="dana@mapleandpine.ca", password="x" * 12, name="Dana")


def test_pure_resolver_over_a_table() -> None:
    table = (
        ClaimCodeRange(0, M(0), M(0), M(0)),
        ClaimCodeRange(1, M(0), M(16452), M(16452)),
        ClaimCodeRange(2, M("16452.01"), M(19452), M("17952.01")),
    )
    assert td1.resolve_code(M(0), table) == ("0", M(0))
    assert td1.resolve_code(M("0.01"), table) == ("1", M(16452))
    assert td1.resolve_code(M(16452), table) == ("1", M(16452))
    assert td1.resolve_code(M("16452.01"), table) == ("2", M("17952.01"))
    assert td1.resolve_code(M(19452), table) == ("2", M("17952.01"))
    assert td1.resolve_code(M("19452.01"), table) == ("X", M("19452.01"))  # beyond the table
    assert td1.resolve_code(M(18000), table, exempt=True) == ("E", M(18000))
    assert td1.resolve_code(M(15000), ()) == ("X", M(15000))  # no table (Quebec)
    assert td1.resolve_code(M(0), ()) == ("0", M(0))
    open_table = (*table[:2], ClaimCodeRange(2, M("16452.01"), None, M(20000)))
    assert td1.resolve_code(M(900000), open_table) == ("2", M(20000))


def test_amount_maps_to_the_code_of_the_edition() -> None:
    january = load()
    cases = {
        M(0): "0",
        M(1): "1",
        M(16452): "1",
        M("16452.01"): "2",
        M(19452): "2",
        M("19452.01"): "3",
        M(40000): "9",
        M(43452): "10",
        M("43452.01"): "X",
    }
    for amount, code in cases.items():
        found = td1.resolve(amount, "FED", D(2026, 3, 15))
        assert (found.code, found.edition_id) == (code, january.pk), amount
    beyond = td1.resolve(M(50000), "FED", D(2026, 3, 15))
    assert beyond.tc == M(50000) and not beyond.from_table
    assert td1.resolve(M(13000), "ON", D(2026, 3, 15)).code == "2"
    quebec = td1.resolve(M(18571), "QC", D(2026, 3, 15))  # no QC table: the amount itself
    assert (quebec.code, quebec.tc, quebec.from_table) == ("X", M(18571), False)
    assert td1.resolve(M(20000), "FED", D(2026, 3, 15), exempt=True).code == "E"


def test_each_edition_uses_its_own_table() -> None:
    load()
    july = load("2026-07-01", bpa=16129, step=4000, open_last=True)
    assert td1.resolve(M(16300), "FED", D(2026, 6, 30)).code == "1"
    on_july = td1.resolve(M(16300), "FED", D(2026, 7, 17))
    assert (on_july.code, on_july.edition_id, on_july.edition_name) == ("2", july.pk, july.name)
    assert td1.resolve(M(900000), "FED", D(2026, 7, 17)).code == "10"  # open last range


def test_code_stored_on_the_claim(org: Organisation, dana: User) -> None:
    maya = worker(org)
    with org_context(org):
        before = td1.capture(maya, "FED", 2026, "20000", user=dana)
        assert (before.claim_code, before.claim_code_edition) == ("", None)  # no edition yet
        january = load()
        fed = td1.capture(maya, "FED", 2026, "20000", user=dana)
        assert fed.pk == before.pk
        assert (fed.claim_code, fed.claim_code_edition) == ("3", january)
        assert (
            td1.capture(maya, "FED", 2026, "0", user=dana, multiple_employers=True).claim_code
            == "0"
        )
        exempt = td1.capture(maya, "ON", 2026, "12989", user=dana, exempt=True)
        assert exempt.claim_code == "E"
        later = td1.capture(maya, "FED", 2027, "16452", user=dana)
        assert later.claim_code == ""  # no 2027 edition loaded: worked out at pay time
