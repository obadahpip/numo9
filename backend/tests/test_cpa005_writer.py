"""E-06-T04 — CPA 005 writer: header A, detail C records (6 segments of 240), trailer Z, fixed-width
1464-character logical records; the built files match the fixture files byte for byte and every
field sits where the standard puts it; a batch's file is generated (payments posted, next file
creation number, checksum, stored) and refused without originator settings or supplier bank
details."""

from __future__ import annotations

import datetime as dt
import hashlib
from decimal import Decimal
from typing import Any

import pytest

from numo9.purchases import cpa005, originators
from numo9.purchases.bill_payments import PaymentRefused
from numo9.purchases.cpa005_validate import validate
from numo9.purchases.models import BillPaymentStatus, PaymentBatch, PaymentBatchStatus
from numo9.tenancy.context import org_context
from tests.cpa005_helpers import FIXTURES, HEADER, credit, seven_payments, two_payments
from tests.payment_helpers import add_payment, batch, fund, payment_books, posted_bill

D = Decimal


def lines(content: bytes) -> list[str]:
    assert content.endswith(b"\r\n")
    return content.decode("ascii").split("\r\n")[:-1]


def test_fixture_files_match_byte_for_byte() -> None:
    assert two_payments() == (FIXTURES / "two_payments.txt").read_bytes()
    assert seven_payments() == (FIXTURES / "seven_payments.txt").read_bytes()


def test_fixed_width_layout() -> None:
    a, c, z = lines(two_payments())
    assert {len(a), len(c), len(z)} == {cpa005.RECORD}
    # Header A: type, count, originator, file number, Julian date 0YYDDD, data centre, currency.
    assert (a[0], a[1:10], a[10:20], a[20:24]) == ("A", "000000001", "AB12345678", "0007")
    assert (a[24:30], a[30:35], a[55:58], a[58:].strip()) == ("026175", "00310", "CAD", "")
    # Detail C, first segment at 25.
    assert (c[0], c[1:10], c[10:20], c[20:24]) == ("C", "000000002", "AB12345678", "0007")
    seg = c[24:264]
    assert seg[0:3] == "450" and seg[3:13] == "0000125050" and seg[13:19] == "026176"
    assert seg[19:28] == "000454321" and seg[28:40] == "000123450001"
    assert seg[40:62] == "0" * 22 and seg[62:65] == "000"
    assert seg[65:80] == "REFINED INT    " and seg[80:110] == "Societe Bois Nord".ljust(30)
    assert seg[110:140] == "Refined Interiors Inc.".ljust(30) and seg[140:150] == "AB12345678"
    assert seg[150:169] == "0007-C0001".ljust(19) and seg[169:178] == "000312345"
    assert seg[178:190] == "1234567".ljust(12) and seg[190:205] == "BILL-0001".ljust(15)
    assert seg[205:229] == " " * 24 and seg[229:240] == "0" * 11
    assert c[264:504].startswith("450000000999") and c[504:] == " " * (cpa005.RECORD - 504)
    # Trailer Z: debits 0, credits total 1350.49 in cents and count 2, corrections 0.
    assert (z[0], z[1:10]) == ("Z", "000000003")
    assert z[24:38] == "0" * 14 and z[38:46] == "0" * 8
    assert z[46:60] == "00000000135049" and z[60:68] == "00000002"
    assert z[68:112] == "0" * 44 and z[112:].strip() == ""


def test_more_than_six_payments_take_two_detail_records() -> None:
    records = lines(seven_payments())
    assert [r[0] for r in records] == ["A", "C", "C", "Z"]
    assert records[2][24:27] == "450" and records[2][264:].strip() == ""
    assert records[3][1:10] == "000000004" and records[3][60:68] == "00000007"


def test_values_that_do_not_fit_are_refused() -> None:
    with pytest.raises(cpa005.Cpa005Error):
        cpa005.build(HEADER, [credit(1, "100000000.00")])
    with pytest.raises(cpa005.Cpa005Error):
        cpa005.build(HEADER, [])
    assert cpa005.julian(dt.date(2028, 12, 31)) == "028366"  # leap year


ORIGINATOR = {
    "originator_id": "AB12345678",
    "data_centre": "00310",
    "short_name": "REFINED INT",
    "long_name": "Refined Interiors Inc.",
    "return_institution": "003",
    "return_transit": "12345",
    "return_account": "1234567",
}


@pytest.fixture
def books(db: Any) -> dict[str, Any]:
    books = payment_books()
    fund(books)
    return books


def eft_batch(books: dict[str, Any], *amounts: str) -> PaymentBatch:
    made = batch(books, "eft")
    for n, amount in enumerate(amounts):
        add_payment(made, posted_bill(books, amount, f"E{made.pk}-{n}"), amount)
    return made


def test_generate_batch_file(books: dict[str, Any]) -> None:
    originators.save_originator(books["bank"], ORIGINATOR, books["owner"])
    originators.save_supplier_bank(books["supplier"], "004", "54321", "000123456789")
    made = eft_batch(books, "300.00", "200.00")
    done = cpa005.generate(made, books["owner"], today=dt.date(2026, 6, 24))
    assert done.status == PaymentBatchStatus.GENERATED and done.file_creation_number == 1
    assert done.file_name == "CPA005-20260625-0001.txt"
    content = done.file_content.encode("ascii")
    assert hashlib.sha256(content).hexdigest() == done.file_sha256
    assert validate(content) == []  # the CPA 005 layout validator (E-06-T05)
    a, c, z = lines(content)
    assert c[24:27] == "450" and c[27:37] == "0000050000"  # one credit for the supplier
    assert z[46:60] == "00000000050000" and done.total == D("500.00")  # file total = batch
    with org_context(books["org"]):
        assert set(made.payments.values_list("status", flat=True)) == {BillPaymentStatus.POSTED}
    second = cpa005.generate(eft_batch(books, "10.00"), books["owner"])
    assert second.file_creation_number == 2


def test_generate_refusals(books: dict[str, Any]) -> None:
    made = eft_batch(books, "100.00")
    with pytest.raises(PaymentRefused) as incomplete:
        cpa005.generate(made, books["owner"])
    assert incomplete.value.code == "purchases.eft.originator_incomplete"
    originators.save_originator(books["bank"], ORIGINATOR, books["owner"])
    with pytest.raises(PaymentRefused) as no_details:
        cpa005.generate(made, books["owner"])
    assert no_details.value.code == "purchases.eft.no_bank_details"
    with org_context(books["org"]):  # nothing was posted
        assert made.payments.get().status == BillPaymentStatus.PENDING
    cheques = batch(books, "cheque")
    with pytest.raises(PaymentRefused) as not_eft:
        cpa005.generate(cheques, books["owner"])
    assert not_eft.value.code == "purchases.eft.not_draft_eft"


def test_file_number_reused_only_after_cancel(books: dict[str, Any]) -> None:
    originators.save_originator(books["bank"], ORIGINATOR, books["owner"])
    originators.save_supplier_bank(books["supplier"], "004", "54321", "000123456789")
    first = cpa005.generate(eft_batch(books, "10.00"), books["owner"])
    with org_context(books["org"]):
        assert cpa005.next_file_number(books["bank"]) == 2
        PaymentBatch.objects.filter(pk=first.pk).update(status=PaymentBatchStatus.CANCELLED)
        PaymentBatch.objects.filter(pk=first.pk).update(file_creation_number=9999)
        assert cpa005.next_file_number(books["bank"]) == 1  # 9999 wraps to the lowest free
