"""The shared EFT service (N-06-T11) — the one entry point other modules use for CPA 005 files.

Payroll direct deposit (``numo9.eft.payroll``, N-06) and supplier payment batches
(``numo9.purchases.cpa005``, E-06) both build, check and number their files here, so there is one
layout, one character set, one validator and one rule for file creation numbers:

- ``build_file(settings, file_creation_number, creation_date, payments, *, allow_past_due=False)``
  → bytes — values checked first (``InvalidInput`` lists every problem), then A, the detail
  records (six payments each), Z. ``settings`` is an ``EFTOriginator``'s ``PlainOriginator``
  (``settings_for``) or a ``Settings`` given by hand (E-06 builds one from its bank account's
  ``BankOriginatorSettings``); ``Payment`` is one credit (or debit).
- ``validate(content)`` / ``decode(content)`` — the validator (N-06-T07).
- ``write_file(originator, payments, …)`` — number, build, re-parse, store encrypted, audit
  (``numo9.eft.files.write``) for sources that keep their files in ``EFTFile``.
- File creation numbers shared across users of one originator ID on one bank account:
  ``numbers_used_by_eft_files(bank_account, originator_id)`` (what E-06 must skip) and
  ``e06_numbers(originator)`` (what an ``EFTOriginator`` must skip: the E-06 batches of the same
  bank account and originator ID — registered in ``sequence.USED_NUMBER_SOURCES`` by
  ``EFTConfig.ready``).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from typing import Any

from . import cpa005, files, originators, validator
from .cpa005 import BuildError, InvalidInput, Payment, Settings
from .files import EFTRefused
from .layout import FIELDS, MAX_AMOUNT, RECORD, SEGMENT, SEGMENT_FIELDS, SEGMENTS, SEPARATORS
from .models import EFTFile, EFTOriginator
from .validator import Decoded, Problem, split_records

__all__ = [
    "FIELDS",
    "MAX_AMOUNT",
    "RECORD",
    "SEGMENT",
    "SEGMENTS",
    "SEGMENT_FIELDS",
    "SEPARATORS",
    "BuildError",
    "Decoded",
    "EFTRefused",
    "InvalidInput",
    "Payment",
    "Problem",
    "Settings",
    "build_file",
    "decode",
    "e06_numbers",
    "julian",
    "numbers_used_by_eft_files",
    "separator_for",
    "settings_for",
    "split_records",
    "validate",
    "write_file",
]

julian = cpa005.julian
write_file = files.write


def settings_for(originator: EFTOriginator) -> originators.PlainOriginator:
    return originators.plain(originator)


def separator_for(newline: bytes) -> str:
    """The ``record_separator`` setting of a line end (``b"\\r\\n"`` → ``crlf``)."""
    for name, value in SEPARATORS.items():
        if value == newline:
            return name
    raise BuildError("eft.file.separator", "unknown record separator %(value)r", value=newline)


def build_file(
    settings: cpa005.OriginatorSettings,
    file_creation_number: int,
    creation_date: dt.date,
    payments: Sequence[Payment],
    *,
    allow_past_due: bool = False,
) -> bytes:
    """The CPA 005 file (module docstring). ``allow_past_due`` skips the due-date check for
    sources that let the bank decide (E-06 kept its behaviour)."""
    return cpa005.build_file(
        settings, file_creation_number, creation_date, payments, check_due_date=not allow_past_due
    )


def validate(content: bytes) -> list[Problem]:
    return validator.validate(content)


def decode(content: bytes) -> Decoded:
    return validator.decode(content)


def numbers_used_by_eft_files(bank_account: Any, originator_id: str) -> set[int]:
    """File creation numbers of live EFT files whose originator sends from ``bank_account`` under
    ``originator_id`` (an E-06 batch of that account skips them)."""
    if bank_account is None or not originator_id:
        return set()
    used: set[int] = set()
    candidates = EFTOriginator._base_manager.filter(
        organisation_id=bank_account.organisation_id, bank_account=bank_account
    )
    for row in candidates:
        if (row.originator_id or "").upper() != originator_id.upper():
            continue
        used |= set(
            EFTFile._base_manager.filter(originator=row, deleted_at__isnull=True).values_list(
                "file_creation_number", flat=True
            )
        )
    return used


def e06_numbers(originator: EFTOriginator) -> set[int]:
    """Numbers the E-06 batches (not cancelled) of the originator's bank account used under the
    same originator ID (``sequence.USED_NUMBER_SOURCES``)."""
    if originator.bank_account_id is None:
        return set()
    from numo9.purchases.models import (
        BankOriginatorSettings,
        PaymentBatch,
        PaymentBatchStatus,
    )

    settings = BankOriginatorSettings._base_manager.filter(
        bank_account_id=originator.bank_account_id
    ).first()
    if (
        settings is None
        or (settings.originator_id or "").upper() != (originator.originator_id or "").upper()
    ):
        return set()
    return {
        int(n)
        for n in PaymentBatch._base_manager.filter(
            bank_account_id=originator.bank_account_id, file_creation_number__isnull=False
        )
        .exclude(status=PaymentBatchStatus.CANCELLED)
        .values_list("file_creation_number", flat=True)
        if n is not None
    }
