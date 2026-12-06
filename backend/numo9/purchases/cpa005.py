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

``build(header, credits)`` → bytes (pure; the fixture files are built with it) — since N-06-T11 a
thin adapter over the shared EFT service ``numo9.eft.service`` (one layout, character set and
validator for payroll and supplier files; the E-06 fixture files are unchanged byte for byte).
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
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from numo9.eft import service as eft

# The layout and the builder live in the shared EFT service (N-06-T11): these names stay for the
# E-06 callers and tests.
RECORD = eft.RECORD
SEGMENT = eft.SEGMENT
SEGMENTS = eft.SEGMENTS
FIELDS = eft.FIELDS
SEGMENT_FIELDS = eft.SEGMENT_FIELDS
MAX_AMOUNT = eft.MAX_AMOUNT
NEWLINE = b"\r\n"
CURRENCY = "CAD"
julian = eft.julian
#: A value the CPA 005 layout can't hold (the shared builder's error).
Cpa005Error = eft.BuildError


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


def build(header: Header, credits: list[Credit], *, newline: bytes = NEWLINE) -> bytes:
    """The CPA 005 file (module docstring), written by the shared builder
    (``numo9.eft.service.build_file``). The due date isn't checked against the creation date:
    E-06 leaves that to the bank, as before."""
    settings = eft.Settings(
        originator_id=header.originator_id,
        data_centre=header.data_centre,
        short_name=header.short_name,
        long_name=header.long_name,
        return_institution=header.return_institution,
        return_transit=header.return_transit,
        return_account=header.return_account,
        transaction_code=header.transaction_code,
        currency=header.currency,
        record_separator=eft.separator_for(newline),
    )
    payments = [
        eft.Payment(
            amount=c.amount,
            due_date=c.due_date,
            institution=c.institution,
            transit=c.transit,
            account=c.account,
            payee_name=c.payee_name,
            cross_reference=c.cross_reference,
            sundry=c.sundry,
        )
        for c in credits
    ]
    return eft.build_file(
        settings, header.file_creation_number, header.creation_date, payments, allow_past_due=True
    )


# ---- generating a batch's file -------------------------------------------------------------


def _refuse(message: str, code: str, **params: Any) -> Any:
    from .bill_payments import PaymentRefused

    return PaymentRefused(message, code=code, params=params or None)


def next_file_number(bank_account: Any) -> int:
    """The bank account's next file creation number: one more than the last one used by a batch
    that isn't cancelled, from 1, after 9999 back to the lowest free one; numbers of payroll EFT
    files sent from the account under the same originator ID are skipped too (N-06-T11)."""
    from .models import PaymentBatch, PaymentBatchStatus

    used = set(
        PaymentBatch._base_manager.filter(
            bank_account=bank_account, file_creation_number__isnull=False
        )
        .exclude(status=PaymentBatchStatus.CANCELLED)
        .values_list("file_creation_number", flat=True)
    )
    # Numbers the shared EFT service already sent from this account under the same originator
    # ID (payroll direct deposit, N-06-T11): a bank never sees one number twice.
    from .originators import originator_for

    settings = originator_for(bank_account)
    if settings is not None:
        used |= eft.numbers_used_by_eft_files(bank_account, settings.originator_id or "")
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
