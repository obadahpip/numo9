"""CPA Standard 005 writer (E-06-T04): the EFT file of a payment batch — credits (payments to
suppliers) in the Payments Canada **Standard 005** layout banks accept for direct deposit /
accounts-payable files.

**Layout.** A file is a sequence of fixed-width **logical records of 1464 characters**, each
ended by CR LF (``NEWLINE``; banks accept the record stream with line ends — a per-bank profile
can drop them):

- **A — header** (one): record type ``A``, logical record count (9, the record's sequence in the
  file, from 000000001), originator ID (10), file creation number (4), creation date (``0YYDDD``,
  the Julian date), destination data centre (5), the direct clearer's communication area (20,
  blank), currency (``CAD``), filler (blank to 1464);
- **C — credit detail** (one or more): record type ``C``, record count, originator ID, file
  creation number, then **up to 6 segments of 240 characters** (24 + 6 × 240 = 1464), one
  payment each — transaction type (3), amount in cents (10), date funds are available
  (``0YYDDD``), the payee's institution ID (9: ``0`` + institution 3 + transit 5), the payee's
  account (12, left-justified), item trace number (22 zeros — the bank fills it), stored
  transaction type (3 zeros), originator short name (15), payee name (30), originator long name
  (30), originating direct clearer's user ID (10, the originator ID), originator's cross
  reference (19), the return institution ID (9) and account (12), originator's sundry
  information (15), filler (22 blanks), settlement code (2 blanks), invalid data element ID
  (11 zeros). Unused segments of the last C record are blank;
- **Z — trailer** (one): record type ``Z``, record count, originator ID, file creation number,
  total value (14, cents) and number (8) of debits, of credits, of error corrections E and F —
  this file has only credits; filler to 1464.

Alphanumeric fields are left-justified and blank-filled, numeric fields right-justified and
zero-filled; text is ASCII (accents dropped, so ``Société`` → ``Societe``) — values that don't
fit are cut. ``FIELDS`` names every field's position (1-based, inclusive), shared with the
validator (``cpa005_validate``, E-06-T05).

**One payment per supplier.** A batch's bill payments are grouped by supplier (one EFT credit per
payee, cross reference = the batch's file id and the supplier's number, sundry = the bills'
numbers), so the file's credit total = the batch total.

``build(header, credits)`` → bytes (pure; the fixture files are built with it).
``generate(batch, user)`` — post the batch's pending payments (E-06-T02), take the next file
creation number of the bank account (1–9999, never one a batch that isn't cancelled already
uses: ``purchases.eft.file_number_used``), write the file, store it (encrypted: it holds account
numbers) with its name and SHA-256, and move the batch to *File ready*. Refused: not an EFT batch
or not a draft; the bank account's originator settings incomplete
(``purchases.eft.originator_incomplete``, naming the fields); a supplier without bank details
(``purchases.eft.no_bank_details``, naming them); an amount over 99 999 999.99.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

RECORD = 1464
SEGMENT = 240
SEGMENTS = 6
NEWLINE = b"\r\n"
CURRENCY = "CAD"
MAX_AMOUNT = Decimal("99999999.99")

#: record type → ordered (field, start, end, kind) — 1-based inclusive positions; kind ``n``
#: numeric (zero-filled), ``a`` alphanumeric (blank-filled).
FIELDS: dict[str, tuple[tuple[str, int, int, str], ...]] = {
    "A": (
        ("record_type", 1, 1, "a"),
        ("record_count", 2, 10, "n"),
        ("originator_id", 11, 20, "a"),
        ("file_creation_number", 21, 24, "n"),
        ("creation_date", 25, 30, "n"),
        ("data_centre", 31, 35, "n"),
        ("communication_area", 36, 55, "a"),
        ("currency", 56, 58, "a"),
        ("filler", 59, 1464, "a"),
    ),
    "C": (
        ("record_type", 1, 1, "a"),
        ("record_count", 2, 10, "n"),
        ("originator_id", 11, 20, "a"),
        ("file_creation_number", 21, 24, "n"),
    ),
    "Z": (
        ("record_type", 1, 1, "a"),
        ("record_count", 2, 10, "n"),
        ("originator_id", 11, 20, "a"),
        ("file_creation_number", 21, 24, "n"),
        ("debit_value", 25, 38, "n"),
        ("debit_count", 39, 46, "n"),
        ("credit_value", 47, 60, "n"),
        ("credit_count", 61, 68, "n"),
        ("e_value", 69, 82, "n"),
        ("e_count", 83, 90, "n"),
        ("f_value", 91, 104, "n"),
        ("f_count", 105, 112, "n"),
        ("filler", 113, 1464, "a"),
    ),
}
#: The fields of one 240-character segment of a C (or D) record, 1-based within the segment.
SEGMENT_FIELDS: tuple[tuple[str, int, int, str], ...] = (
    ("transaction_type", 1, 3, "n"),
    ("amount", 4, 13, "n"),
    ("due_date", 14, 19, "n"),
    ("institution_id", 20, 28, "n"),
    ("account", 29, 40, "a"),
    ("trace_number", 41, 62, "n"),
    ("stored_transaction_type", 63, 65, "n"),
    ("short_name", 66, 80, "a"),
    ("payee_name", 81, 110, "a"),
    ("long_name", 111, 140, "a"),
    ("user_id", 141, 150, "a"),
    ("cross_reference", 151, 169, "a"),
    ("return_institution_id", 170, 178, "n"),
    ("return_account", 179, 190, "a"),
    ("sundry", 191, 205, "a"),
    ("filler", 206, 227, "a"),
    ("settlement_code", 228, 229, "a"),
    ("invalid_data_element", 230, 240, "n"),
)


class Cpa005Error(ValueError):
    """A value the CPA 005 layout can't hold."""


def ascii_text(value: Any) -> str:
    """Plain ASCII, accents dropped, one space between words."""
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.encode("ascii", "ignore").decode("ascii")
    return " ".join("".join(c if 32 <= ord(c) < 127 else " " for c in text).split())


def alpha(value: Any, width: int) -> str:
    return ascii_text(value)[:width].ljust(width)


def numeric(value: int | str, width: int) -> str:
    text = str(value)
    if not text.isdigit() or len(text) > width:
        raise Cpa005Error(f"{text!r} doesn't fit {width} digits")
    return text.rjust(width, "0")


def julian(day: dt.date) -> str:
    """``0YYDDD``: 0, the year's last two digits, the day of the year."""
    return f"0{day.year % 100:02d}{day.timetuple().tm_yday:03d}"


def cents(amount: Decimal) -> int:
    value = Decimal(amount).quantize(Decimal("0.01"))
    if value <= 0 or value > MAX_AMOUNT:
        raise Cpa005Error(f"amount {value} out of range")
    return int(value * 100)


def institution_id(institution: str, transit: str) -> str:
    return numeric(f"0{numeric(institution, 3)}{numeric(transit, 5)}", 9)


@dataclass(frozen=True)
class Header:
    originator_id: str
    file_creation_number: int
    creation_date: dt.date
    data_centre: str
    short_name: str
    long_name: str
    return_institution: str
    return_transit: str
    return_account: str
    transaction_code: str = "450"
    currency: str = CURRENCY


@dataclass(frozen=True)
class Credit:
    amount: Decimal
    due_date: dt.date
    institution: str
    transit: str
    account: str
    payee_name: str
    cross_reference: str
    sundry: str = ""


def _prefix(kind: str, count: int, header: Header) -> str:
    return (
        kind
        + numeric(count, 9)
        + alpha(header.originator_id, 10)
        + numeric(header.file_creation_number, 4)
    )


def header_record(header: Header) -> str:
    record = (
        _prefix("A", 1, header)
        + julian(header.creation_date)
        + numeric(header.data_centre, 5)
        + " " * 20
        + alpha(header.currency, 3)
    )
    return record.ljust(RECORD)


def segment(header: Header, credit: Credit) -> str:
    text = (
        numeric(header.transaction_code, 3)
        + numeric(cents(credit.amount), 10)
        + julian(credit.due_date)
        + institution_id(credit.institution, credit.transit)
        + alpha(credit.account, 12)
        + "0" * 22
        + "000"
        + alpha(header.short_name, 15)
        + alpha(credit.payee_name, 30)
        + alpha(header.long_name, 30)
        + alpha(header.originator_id, 10)
        + alpha(credit.cross_reference, 19)
        + institution_id(header.return_institution, header.return_transit)
        + alpha(header.return_account, 12)
        + alpha(credit.sundry, 15)
        + " " * 22
        + "  "
        + "0" * 11
    )
    assert len(text) == SEGMENT  # noqa: S101 — the layout adds up
    return text


def trailer_record(header: Header, count: int, credits: list[Credit]) -> str:
    total = sum(cents(c.amount) for c in credits)
    record = (
        _prefix("Z", count, header)
        + numeric(0, 14)
        + numeric(0, 8)
        + numeric(total, 14)
        + numeric(len(credits), 8)
        + numeric(0, 14)
        + numeric(0, 8)
        + numeric(0, 14)
        + numeric(0, 8)
    )
    return record.ljust(RECORD)


def records(header: Header, credits: list[Credit]) -> list[str]:
    """The file's logical records: A, the C records (6 payments each), Z."""
    if not credits:
        raise Cpa005Error("a file has at least one payment")
    out = [header_record(header)]
    for start in range(0, len(credits), SEGMENTS):
        chunk = credits[start : start + SEGMENTS]
        body = "".join(segment(header, c) for c in chunk)
        out.append((_prefix("C", len(out) + 1, header) + body).ljust(RECORD))
    out.append(trailer_record(header, len(out) + 1, credits))
    for record in out:
        assert len(record) == RECORD  # noqa: S101
    return out


def build(header: Header, credits: list[Credit], *, newline: bytes = NEWLINE) -> bytes:
    """The CPA 005 file (module docstring)."""
    return b"".join(r.encode("ascii") + newline for r in records(header, credits))


# ---- generating a batch's file -------------------------------------------------------------


def _refuse(message: str, code: str, **params: Any) -> Any:
    from .bill_payments import PaymentRefused

    return PaymentRefused(message, code=code, params=params or None)


def next_file_number(bank_account: Any) -> int:
    """The bank account's next file creation number: one more than the last one used by a batch
    that isn't cancelled, from 1, after 9999 back to the lowest free one."""
    from .models import PaymentBatch, PaymentBatchStatus

    used = set(
        PaymentBatch._base_manager.filter(
            bank_account=bank_account, file_creation_number__isnull=False
        )
        .exclude(status=PaymentBatchStatus.CANCELLED)
        .values_list("file_creation_number", flat=True)
    )
    last = (
        PaymentBatch._base_manager.filter(
            bank_account=bank_account, file_creation_number__isnull=False
        )
        .order_by("-generated_at", "-pk")
        .values_list("file_creation_number", flat=True)
        .first()
    )
    start = (int(last) % 9999) + 1 if last else 1
    for step in range(9999):
        number = (start - 1 + step) % 9999 + 1
        if number not in used:
            return number
    raise _refuse(  # pragma: no cover — 9999 open files on one account
        "Every file creation number is in use.", "purchases.eft.file_number_used"
    )


def credits_of(batch: Any) -> list[Credit]:
    """One credit per supplier of the batch's payments that aren't void (module docstring)."""
    from django.utils.translation import gettext as _

    from .models import BillPaymentStatus, SupplierBankDetails

    by_supplier: dict[Any, list[Any]] = defaultdict(list)
    rows = (
        batch.payments.exclude(status=BillPaymentStatus.VOID)
        .select_related("contact", "bill")
        .order_by("contact__display_name", "pk")
    )
    for row in rows:
        by_supplier[row.contact].append(row)
    missing = []
    made: list[Credit] = []
    file_id = int(batch.file_creation_number or 0)
    for supplier, payments in by_supplier.items():
        details = SupplierBankDetails._base_manager.filter(contact=supplier).first()
        if details is None or not details.account_number:
            missing.append(supplier.display_name)
            continue
        total = sum((Decimal(p.amount) for p in payments), Decimal("0"))
        if total > MAX_AMOUNT:
            raise _refuse(
                _("%(supplier)s is paid more than an EFT file can carry (99,999,999.99)."),
                "purchases.eft.amount_too_large",
                supplier=supplier.display_name,
            )
        bills = " ".join(p.bill.number for p in payments if p.bill.number)
        made.append(
            Credit(
                amount=total,
                due_date=batch.payment_date,
                institution=details.institution,
                transit=details.transit,
                account=details.account_number,
                payee_name=supplier.legal_name or supplier.display_name,
                cross_reference=f"{file_id:04d}-{supplier.number or supplier.pk}",
                sundry=bills,
            )
        )
    if missing:
        raise _refuse(
            _("Add EFT bank details for %(suppliers)s, or take them out of the batch."),
            "purchases.eft.no_bank_details",
            suppliers=", ".join(missing),
        )
    return made


def file_name(batch: Any) -> str:
    return f"CPA005-{batch.payment_date:%Y%m%d}-{batch.file_creation_number:04d}.txt"


def generate(batch: Any, user: Any = None, *, today: dt.date | None = None) -> Any:
    """Post, number, write and store the batch's EFT file (module docstring)."""
    from django.db import transaction
    from django.utils import timezone
    from django.utils.translation import gettext as _

    from numo9.audit import service as audit
    from numo9.tenancy.context import org_context

    from . import bill_payments
    from .models import PaymentBatch, PaymentBatchStatus, PaymentMethod
    from .originators import originator_for, ready_for_eft

    person = user if getattr(user, "is_authenticated", False) else None
    with org_context(batch.organisation), transaction.atomic():
        locked = PaymentBatch._base_manager.select_for_update().get(pk=batch.pk)
        if locked.method != PaymentMethod.EFT or locked.status != PaymentBatchStatus.DRAFT:
            raise _refuse(
                _("Only a draft EFT batch makes a CPA 005 file."), "purchases.eft.not_draft_eft"
            )
        settings = originator_for(locked.bank_account)
        missing = ready_for_eft(settings)
        if missing or settings is None:
            raise _refuse(
                _("Complete the EFT settings of %(account)s first: %(fields)s."),
                "purchases.eft.originator_incomplete",
                account=str(locked.bank_account),
                fields=", ".join(missing),
            )
        locked.file_creation_number = next_file_number(locked.bank_account)
        credits = credits_of(locked)  # before posting: missing bank details refuse first
        number = locked.file_creation_number
        bill_payments.post_batch(locked, person)
        locked.refresh_from_db()
        locked.file_creation_number = number
        header = Header(
            originator_id=settings.originator_id,
            file_creation_number=locked.file_creation_number,
            creation_date=today or timezone.localdate(),
            data_centre=settings.data_centre,
            short_name=settings.short_name,
            long_name=settings.long_name,
            return_institution=settings.return_institution,
            return_transit=settings.return_transit,
            return_account=settings.return_account,
            transaction_code=settings.transaction_code or "450",
            currency=locked.bank_account.currency or CURRENCY,
        )
        content = build(header, credits)
        locked.file_name = file_name(locked)
        locked.file_sha256 = hashlib.sha256(content).hexdigest()
        locked.file_content = content.decode("ascii")
        locked.generated_at = timezone.now()
        locked.status = PaymentBatchStatus.GENERATED
        locked.save()
        audit.record(
            "purchases.payment_batch.file_generated",
            obj=locked,
            changes={"status": [PaymentBatchStatus.DRAFT, PaymentBatchStatus.GENERATED]},
            meta={
                "file": locked.file_name,
                "file_creation_number": locked.file_creation_number,
                "sha256": locked.file_sha256,
                "payments": len(credits),
                "total": f"{locked.total:.2f}",
            },
            actor=person,
        )
        return locked
