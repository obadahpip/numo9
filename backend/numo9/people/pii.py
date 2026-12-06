"""The one door to a worker's sensitive values (M-01-T03): SIN and direct-deposit bank details.

The columns are S-03 ``EncryptedField``s (``Worker.sin``, ``bank_institution``, ``bank_transit``,
``bank_account``): the database only ever holds ``n9e1:<key id>:…`` ciphertext. Code outside this
module never reads or writes those attributes (``tests/test_people_pii.py`` scans the package):

- ``set_sin`` / ``set_bank`` — normalise (digits only) and store; ``set_sin`` keeps
  ``sin_last3`` in step for masked lists;
- ``sin_masked`` (``*** *** 286``), ``bank_masked`` (``•••• 4521``) — what screens,
  exports and serializers show;
- ``has_sin`` / ``has_bank``;
- ``plain_sin`` / ``plain_bank`` — the clear values, for the audited reveal endpoint (M-01-T08 /
  T10) and, later, slips, ROE and the EFT file. Never log or serialise their result.

The bank accessors also take a ``DirectDepositSubmission`` (M-04-T07: details submitted with a
void cheque, waiting for verification); ``submission_masked`` reads its cached last four digits.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .models import DirectDepositSubmission, Worker

#: Records holding bank details: the worker, and a direct-deposit submission (M-04-T07).
BankHolder = Worker | DirectDepositSubmission

SIN_MASK = "*** ***"
ACCOUNT_MASK = "••••"


def digits(value: str | None) -> str:
    """``046 454-286`` → ``046454286``."""
    return re.sub(r"\D", "", value or "")


def set_sin(worker: Worker, value: str | None) -> None:
    """Store a SIN (spaces / dashes removed; empty clears it) and its cached last three digits.

    Validation (check digit, temporary SIN expiry, uniqueness) is ``numo9.people.sin``'s job."""
    from .sin import compact

    clean = compact(value)  # separators only: letters stay so validation refuses them
    worker.sin = clean
    worker.sin_last3 = clean[-3:] if clean else ""


def has_sin(worker: Worker) -> bool:
    return bool(worker.sin_last3)


def sin_masked(worker: Worker) -> str:
    """``*** *** 286`` from the cached digits (nothing is decrypted); ``""`` without a SIN."""
    return f"{SIN_MASK} {worker.sin_last3}" if worker.sin_last3 else ""


def plain_sin(worker: Worker) -> str:
    """The clear SIN — only for the audited reveal and statutory outputs."""
    return worker.sin or ""


@dataclass(frozen=True)
class Bank:
    institution: str
    transit: str
    account: str


def set_bank(
    worker: BankHolder, institution: str | None, transit: str | None, account: str | None
) -> None:
    worker.bank_institution = digits(institution)
    worker.bank_transit = digits(transit)
    worker.bank_account = digits(account)
    if isinstance(worker, DirectDepositSubmission):
        worker.account_last4 = worker.bank_account[-4:]


def has_bank(worker: BankHolder) -> bool:
    return bool(worker.bank_account)


def plain_bank(worker: BankHolder) -> Bank:
    return Bank(worker.bank_institution or "", worker.bank_transit or "", worker.bank_account or "")


def submission_masked(submission: DirectDepositSubmission) -> str:
    """``•••• 4521`` from the cached digits (nothing is decrypted)."""
    return f"{ACCOUNT_MASK} {submission.account_last4}" if submission.account_last4 else ""


def bank_masked(worker: BankHolder) -> str:
    """``•••• 4521`` — the account's last four digits; ``""`` without bank details. Institution
    and transit stay hidden too (they come with the account in the reveal)."""
    account = worker.bank_account or ""
    return f"{ACCOUNT_MASK} {account[-4:]}" if account else ""
