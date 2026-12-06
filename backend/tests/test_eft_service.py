"""N-06-T11 — the builder as a shared service: E-06 supplier batches write through it.

Acceptance: the E-06 tests reuse the builder (tests/test_cpa005_writer.py,
tests/test_cpa005_validator.py, tests/test_payment_batches_api.py run against
numo9.purchases.cpa005 / cpa005_validate, which now delegate to numo9.eft.service). Here: the
E-06 module's layout, builder and validator *are* the shared ones; the E-06 reference files come
out of the shared builder; an E-06 past payment date is still left to the bank; file creation
numbers never collide between payroll and E-06 when they share an originator ID on one bank
account — in both directions — and don't interfere when the IDs differ.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.db import transaction

from numo9.eft import layout, sequence, service
from numo9.purchases import cpa005 as e06
from numo9.purchases import cpa005_validate, originators
from numo9.purchases.models import PaymentBatchStatus, PaymentMethod
from numo9.tenancy.context import org_context
from tests.cpa005_helpers import FIXTURES, HEADER, credit, seven_payments, two_payments
from tests.eft_helpers import originator
from tests.payment_helpers import batch, payment_books


def test_e06_uses_the_shared_layout_builder_and_validator() -> None:
    assert e06.FIELDS is layout.FIELDS and e06.SEGMENT_FIELDS is layout.SEGMENT_FIELDS
    assert e06.RECORD == layout.RECORD and e06.Cpa005Error is service.BuildError
    assert cpa005_validate.validate is service.validate
    assert two_payments() == (FIXTURES / "two_payments.txt").read_bytes()
    assert seven_payments() == (FIXTURES / "seven_payments.txt").read_bytes()
    assert service.validate(seven_payments()) == []


def test_e06_past_payment_date_is_left_to_the_bank() -> None:
    from dataclasses import replace

    late = replace(HEADER, creation_date=dt.date(2026, 7, 1))  # after the 2026-06-25 due date
    assert service.validate(e06.build(late, [credit(1)])) == []
    with pytest.raises(service.InvalidInput) as caught:
        service.build_file(
            service.Settings(
                originator_id="AB12345678",
                data_centre="00310",
                short_name="X",
                long_name="X",
                return_institution="003",
                return_transit="12345",
                return_account="1234567",
            ),
            1,
            dt.date(2026, 7, 1),
            [
                service.Payment(
                    amount=credit(1).amount,
                    due_date=dt.date(2026, 6, 25),
                    institution="004",
                    transit="54321",
                    account="1234567",
                    payee_name="A",
                )
            ],
        )
    assert caught.value.problems[0].code == "eft.due_date.past"


def test_e06_newline_variant_maps_to_the_separator_setting() -> None:
    lf = e06.build(HEADER, [credit(1)], newline=b"\n")
    assert lf == e06.build(HEADER, [credit(1)]).replace(b"\r\n", b"\n")
    assert service.separator_for(b"") == "none"


@pytest.fixture
def books(db: Any) -> dict[str, Any]:
    books = payment_books()
    originators.save_originator(
        books["bank"],
        {
            "originator_id": "MPS0012345",
            "data_centre": "00310",
            "short_name": "REFINED INT",
            "long_name": "Refined Interiors Inc.",
            "return_institution": "003",
            "return_transit": "12345",
            "return_account": "1234567",
        },
    )
    return books


def e06_batch(books: dict[str, Any], number: int) -> Any:
    return batch(
        books,
        PaymentMethod.EFT,
        file_creation_number=number,
        file_sha256="ab" * 32,
        status=PaymentBatchStatus.GENERATED,
    )


def take(row: Any) -> int:
    with org_context(row.organisation), transaction.atomic():
        return sequence.allocate(row)


def test_payroll_skips_numbers_e06_sent_under_the_same_originator(books: dict[str, Any]) -> None:
    payroll = originator(books["org"], bank_account=books["bank"])  # same ID MPS0012345
    e06_batch(books, 1)
    e06_batch(books, 2)
    assert service.e06_numbers(payroll) == {1, 2}
    assert take(payroll) == 3


def test_e06_skips_numbers_payroll_sent_under_the_same_originator(books: dict[str, Any]) -> None:
    from numo9.eft.models import EFTFile

    payroll = originator(books["org"], bank_account=books["bank"])
    number = take(payroll)
    with org_context(books["org"]):
        EFTFile(
            organisation=books["org"],
            originator=payroll,
            source_type="payroll.payrun",
            source_id="x",
            file_creation_number=number,
            creation_date=dt.date(2026, 12, 9),
            due_date=dt.date(2026, 12, 11),
            file_name="f.txt",
            content="A",
            sha256="0" * 64,
            payment_count=1,
            total="1.00",
        ).save()
        assert service.numbers_used_by_eft_files(books["bank"], "mps0012345") == {1}
        assert e06.next_file_number(books["bank"]) == 2


def test_different_originator_ids_do_not_interfere(books: dict[str, Any]) -> None:
    payroll = originator(books["org"], bank_account=books["bank"], originator_id="PAY0000001")
    e06_batch(books, 1)
    assert service.e06_numbers(payroll) == set() and take(payroll) == 1
    other = originator(books["org"], name="No account", is_default=False)
    assert service.e06_numbers(other) == set()
